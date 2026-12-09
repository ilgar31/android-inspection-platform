package org.androidinspection.core

import java.util.UUID
import java.util.concurrent.ConcurrentLinkedQueue
import java.util.concurrent.Executors
import java.util.concurrent.TimeUnit
import java.util.concurrent.atomic.AtomicBoolean
import java.util.concurrent.atomic.AtomicInteger
import kotlinx.serialization.json.*
import org.junit.Assert.*
import org.junit.Test

/** Synthetic unit adapter only; this class is never included in an APK. */
private class TestModules : ModuleRunner {
    private val worker = Executors.newSingleThreadExecutor()
    val reads = AtomicInteger()
    private var cancellation: Cancellation? = null
    val nativeDone = AtomicBoolean(true)
    override fun start(code: String, mode: String, context: WorkContext, completed: (Observation?, String?) -> Unit): WorkHandle {
        cancellation = context.cancellation; nativeDone.set(false)
        val future=worker.submit {
            var value: JsonPrimitive?=null; var reason: String?=null
            try {
                if(mode=="manual") value=context.requestAction(ActionSpec("number","charge_percent"))
                if(mode=="interactive") context.requestAction(ActionSpec("confirm","confirm_memory"))
                context.checkpoint();reads.incrementAndGet()
            } catch (_: InterruptedException) { reason="cancelled" }
            finally { nativeDone.set(true) }
            val metrics=CoreContracts.units.getValue(code).map { (field,unit) ->
                val measured= mode!="manual" || field=="battery.charge"
                val v= if(!measured) null else value ?: when(unit) {
                    "percent" -> JsonPrimitive(50.0);"celsius"->JsonPrimitive(25.0);"millivolts"->JsonPrimitive(4000)
                    "bytes"->JsonPrimitive(100L);"boolean"->JsonPrimitive(false)
                    "text"->JsonPrimitive("synthetic");else->JsonPrimitive(if(field=="battery.power_source")"usb" else "charging")
                }
                Metric(field,v,unit,if(measured)"MEASURED" else "UNKNOWN",if(measured)"test.synthetic" else null,if(measured)null else "not_available")
            }
            completed(if(reason==null)Observation(metrics,if(mode=="manual")"manual" else "android_api",
                if(mode=="manual")"operator.reported" else if(code=="battery.basic")"android.action_battery_changed" else "android.activity_manager",UUID.randomUUID().toString()) else null,reason)
        }
        return object:WorkHandle {
            override fun cancel(){ context.cancellation.cancelled.set(true);future.cancel(true) }
            override fun done()=nativeDone.get()
        }
    }
    override fun close(){cancellation?.cancelled?.set(true);worker.shutdownNow()}
    fun join(){assertTrue(worker.awaitTermination(2,TimeUnit.SECONDS))}
}
private class Harness : AutoCloseable {
    var time=0L;var seq=0;val session=UUID.randomUUID().toString()
    val modules=TestModules();val output=ConcurrentLinkedQueue<CoreMessage>();val aborted=mutableListOf<String>()
    val c=SessionController({time},modules,{kind,p,code,attempt->output.add(CoreMessage(CoreContracts.VERSION,session,
        UUID.randomUUID().toString(),seq++,kind,code,attempt,"2026-12-09T00:00:00Z",p))},{code,_->aborted.add(code)})
    init {c.bindSession(session)}
    fun send(kind:String,p:JsonObject,code:String?=null,attempt:Int?=null):CoreMessage {
        val m=CoreMessage(CoreContracts.VERSION,session,UUID.randomUUID().toString(),seq++,kind,code,attempt,"2026-12-09T00:00:00Z",p)
        c.receive(CoreContracts.decode(CoreContracts.payload(m).toString().toByteArray()));return m
    }
    fun ready(limits:Limits=Limits()) {
        send("SESSION_START",CoreContracts.payload(SessionStart(listOf("battery.basic","memory.basic"),limits)))
        c.foreground();assertTrue(c.authorize());assertFalse(c.authorize())
    }
    fun start(code:String="battery.basic",mode:String="automatic",attempt:Int=1,run:String=UUID.randomUUID().toString()):CoreMessage =
        send("TEST_START",CoreContracts.payload(Start(run,"1.0.0",mode)),code,attempt)
    fun until(check:()->Boolean) {val end=System.nanoTime()+2_000_000_000;while(!check()&&System.nanoTime()<end)Thread.sleep(2);assertTrue(check())}
    override fun close(){c.lost();modules.close();modules.join()}
}

class SessionControllerTest {
    @Test fun noConsentNoWorkAndTwoTestsRetryKeepHistory() = Harness().use { h->
        h.start();assertEquals(0,h.modules.reads.get())
        h.ready();h.start();h.until{h.c.history().size==1}
        h.start("memory.basic");h.until{h.c.history().size==2}
        h.start(attempt=2);h.until{h.c.history().size==3}
        assertEquals(3,h.modules.reads.get());assertEquals(3,h.c.history().keys.size)
        assertEquals(3,h.c.history().values.map{it.sample_id}.distinct().size)
    }
    @Test fun interactiveWaitAndManualSourceAreRealActions() = Harness().use {h->
        h.ready();h.start("memory.basic","interactive");h.until{h.c.snapshot().prompt!=null}
        assertEquals(0,h.modules.reads.get());val prompt=h.c.snapshot().prompt!!
        assertFalse(h.c.userAction(UUID.randomUUID().toString(),JsonPrimitive(true)))
        assertTrue(h.c.userAction(prompt.prompt_id,JsonPrimitive(true)));h.until{h.c.history().size==1}
        h.start(mode="manual");h.until{h.c.snapshot().prompt!=null}
        assertFalse(h.c.userAction(h.c.snapshot().prompt!!.prompt_id,JsonPrimitive(101)))
        assertTrue(h.c.userAction(h.c.snapshot().prompt!!.prompt_id,JsonPrimitive(42)))
        h.until{h.c.history().size==2};val r=h.c.history().values.last()
        assertEquals("manual",r.method);assertEquals("operator.reported",r.source)
        assertEquals(1,r.metrics.count{it.status=="MEASURED"});assertEquals("MEASURED",r.status)
    }
    @Test fun cancelStopsActualWaitingWorkerBeforeTerminalThenNextTestRuns() = Harness().use {h->
        h.ready();h.start("memory.basic","interactive");h.until{h.c.snapshot().prompt!=null}
        h.c.cancelTest();h.until{h.c.history().size==1}
        assertTrue(h.modules.nativeDone.get());assertEquals(0,h.modules.reads.get())
        assertEquals("CANCELLED",h.c.history().values.first().status)
        h.start();h.until{h.c.history().size==2};assertEquals(1,h.modules.reads.get())
    }
    @Test fun globalStopIsEmittedBeforeResultAndDoesNotRunAnotherModule() = Harness().use {h->
        h.ready();h.start("memory.basic","interactive");h.until{h.c.snapshot().prompt!=null}
        h.output.clear();h.c.stop();h.until{h.c.history().size==1}
        assertEquals("SESSION_CANCEL",h.output.first().type)
        h.start();assertEquals(0,h.modules.reads.get())
        assertEquals("COMMAND_REJECTED",h.output.last().type)
    }
    @Test fun duplicateRunOrWrongAttemptNeverExecutesTwice() = Harness().use {h->
        h.ready();val first=h.start();h.until{h.c.history().size==1}
        h.start(run=first.payload.getValue("run_id").jsonPrimitive.content,attempt=2)
        h.start(attempt=3)
        assertEquals(1,h.modules.reads.get());assertEquals(1,h.c.history().size)
    }
    @Test fun foreignSessionCannotChangeState() = Harness().use {h->
        val m=CoreMessage(CoreContracts.VERSION,UUID.randomUUID().toString(),UUID.randomUUID().toString(),0,
            "SESSION_CANCEL",null,null,"2026-12-09T00:00:00Z",CoreContracts.payload(ReasonPayload("operator_cancelled")))
        try{h.c.receive(m);fail()}catch(_:IllegalArgumentException){}
        assertEquals("AUTHENTICATING",h.c.snapshot().state)
    }
    @Test fun backgroundAndRotationDoNotRestartOrExtendWork() = Harness().use {h->
        h.ready();h.start("memory.basic","interactive");h.until{h.c.snapshot().prompt!=null}
        val p=h.c.snapshot().prompt!!;h.c.background(true);h.c.foreground()
        assertEquals(p,h.c.snapshot().prompt);assertFalse(h.c.snapshot().resumeRequired)
        h.c.background();h.c.foreground();assertTrue(h.c.snapshot().resumeRequired)
        assertFalse(h.c.userAction(p.prompt_id,JsonPrimitive(true)))
        assertTrue(h.c.resume());assertTrue(h.c.userAction(p.prompt_id,JsonPrimitive(true)))
        h.until{h.c.history().size==1};assertEquals(1,h.modules.reads.get())
    }
    @Test fun repeatedBackgroundConsumesOneCumulativeBudget() = Harness().use {h->
        h.ready(Limits(background_s=5));h.start("memory.basic","interactive");h.until{h.c.snapshot().prompt!=null}
        h.c.background();h.time=3000;h.c.foreground();assertTrue(h.c.resume())
        h.time=4000;h.c.background();h.time=6001;h.c.tick()
        assertTrue("BACKGROUND_TIMEOUT" in h.aborted);assertEquals(0,h.modules.reads.get())
    }
    @Test fun backgroundDoesNotConsumeUserBudget() = Harness().use {h->
        h.ready(Limits(user_s=1,background_s=5));h.start("memory.basic","interactive");h.until{h.c.snapshot().prompt!=null}
        h.time=900;h.c.background();h.time=2000;h.c.tick()
        assertTrue(h.aborted.isEmpty());assertTrue(h.c.history().isEmpty())
        h.c.foreground();assertTrue(h.c.resume());h.time=2101;h.c.tick()
        h.until{h.c.history().size==1};assertEquals("ERROR",h.c.history().values.first().status)
    }
    @Test fun userTimeoutInterruptsActualWaitWithoutMeasurement() = Harness().use {h->
        h.ready(Limits(user_s=1));h.start("memory.basic","interactive");h.until{h.c.snapshot().prompt!=null}
        h.time=1001;h.c.tick();h.until{h.c.history().size==1}
        assertEquals(0,h.modules.reads.get());assertEquals("ERROR",h.c.history().values.first().status)
        assertTrue(h.modules.nativeDone.get())
    }
    @Test fun cumulativeBudgetsMatchPython() {
        var now=0L;val b=AttemptBudget({now},Limits(test_s=10,user_s=20,background_s=5),25000)
        now=4000;b.transition("AWAITING_USER");assertEquals(24000L,b.expires())
        now=8000;b.transition("RUNNING");assertEquals(14000L,b.expires())
        now=10000;b.transition("AWAITING_USER");assertEquals(25000L,b.expires())
        now=12000;b.transition("PAUSED");assertEquals(17000L,b.expires())
        now=13000;b.transition("RUNNING");assertEquals(17000L,b.expires())
    }
    @Test fun permissionReplyIsBoundToRunPromptAndMonotonicDeadline() {
        var now=0L;val port=PermissionCoordinator{now};val run=UUID.randomUUID().toString();val prompt=UUID.randomUUID().toString()
        port.request(run,prompt,"test.permission",setOf("test.permission"),1000)
        assertNull(port.complete(run,UUID.randomUUID().toString(),true))
        assertEquals(false,port.complete(run,prompt,false));assertNull(port.complete(run,prompt,true))
        port.request(run,prompt,"test.permission",setOf("test.permission"),1000)
        now=1000;assertNull(port.complete(run,prompt,true));port.cancel();assertNull(port.snapshot())
    }
    @Test fun sharedBudgetFixture() {
        val fixture=javaClass.classLoader!!.getResourceAsStream("core-state-cases.json")!!.use {CoreContracts.objectFrom(it.readBytes())}
        var now=0L;val b=AttemptBudget({now},Limits(test_s=10,user_s=20,background_s=5),25000)
        for(step in fixture.getValue("budget_trace").jsonArray) {
            val s=step.jsonObject;now=s.getValue("at_ms").jsonPrimitive.long
            b.transition(s.getValue("transition").jsonPrimitive.content)
            assertEquals(s.getValue("expires_ms").jsonPrimitive.long,b.expires())
        }
    }
    @Test fun unresponsiveWorkEscalatesWithoutFalseTerminalResult() {
        var now=0L;val out=mutableListOf<String>();val aborts=mutableListOf<Pair<String,Boolean>>()
        var cancelled=false
        val runner=object:ModuleRunner {
            override fun start(code:String,mode:String,context:WorkContext,completed:(Observation?,String?)->Unit)=object:WorkHandle {
                override fun cancel(){cancelled=true;context.cancellation.cancelled.set(true)}
                override fun done()=false
            }
            override fun close(){cancelled=true}
        }
        val c=SessionController({now},runner,{type,_,_,_->out.add(type)},{code,kill->aborts.add(code to kill)})
        val session=UUID.randomUUID().toString();c.bindSession(session)
        fun message(type:String,p:JsonObject,code:String?=null,attempt:Int?=null)=CoreMessage(CoreContracts.VERSION,session,UUID.randomUUID().toString(),0,type,code,attempt,"2026-12-09T00:00:00Z",p)
        c.receive(message("SESSION_START",CoreContracts.payload(SessionStart(listOf("battery.basic"),Limits(test_s=1)))))
        c.foreground();c.authorize()
        c.receive(message("TEST_START",CoreContracts.payload(Start(UUID.randomUUID().toString(),"1.0.0","automatic")),"battery.basic",1))
        now=1001;c.tick();assertTrue(cancelled);assertTrue(c.history().isEmpty())
        now=6002;c.tick();assertTrue(aborts.contains("CANCEL_TIMEOUT" to true));assertFalse(out.contains("TEST_RESULT"))
        c.lost()
    }
}
