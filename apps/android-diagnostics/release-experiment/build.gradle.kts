import org.jetbrains.kotlin.gradle.dsl.JvmTarget

plugins {
    alias(libs.plugins.android.application)
    alias(libs.plugins.kotlin.android)
    alias(libs.plugins.kotlin.serialization)
}

val identity = System.getenv("INSPECTION_DEVELOPMENT_IDENTITY")?.let { file(it) }
android {
    namespace = "org.androidinspection.release"
    compileSdk = 35
    buildToolsVersion = "35.0.1"
    defaultConfig {
        applicationId = "org.androidinspection.diagnostics.release"
        minSdk = 26
        targetSdk = 35
        versionCode = 2
        versionName = "0.2.0"
    }
    buildFeatures { buildConfig = true }
    flavorDimensions += "protocol"
    productFlavors {
        create("legacy") {
            dimension = "protocol"
            buildConfigField("String", "USB_PROTOCOL", "\"1.1.0\"")
        }
        create("core") {
            dimension = "protocol"
            versionCode = 3
            versionName = "0.3.0"
            buildConfigField("String", "USB_PROTOCOL", "\"1.2.0\"")
        }
    }
    if (identity != null) signingConfigs.create("developmentRelease") {
        storeFile = identity.resolve("release.p12")
        storePassword = identity.resolve("password.txt").readText().trim()
        keyAlias = "inspection-development"
        keyPassword = storePassword
        storeType = "PKCS12"
    }
    buildTypes.getByName("release") {
        isDebuggable = false
        if (identity != null) signingConfig = signingConfigs.getByName("developmentRelease")
    }
    sourceSets.getByName("main").java {
        srcDir("../app/src/main/java")
    }
    sourceSets.getByName("test").resources.srcDir("../../../packages/contracts/fixtures")
    compileOptions {
        sourceCompatibility = JavaVersion.VERSION_17
        targetCompatibility = JavaVersion.VERSION_17
    }
    lint { abortOnError = true }
}
kotlin { compilerOptions { jvmTarget.set(JvmTarget.JVM_17) } }
dependencyLocking { lockAllConfigurations() }
dependencies {
    implementation(libs.serialization.json)
    testImplementation(libs.junit)
}
