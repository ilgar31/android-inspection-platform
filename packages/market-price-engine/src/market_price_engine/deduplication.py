from .models import Offer


def deduplicate(offers: list[Offer]) -> tuple[list[Offer], int, int]:
    """Union stable identities across channels; newest observation wins per component."""
    parent = list(range(len(offers)))

    def root(index):
        while parent[index] != index:
            parent[index] = parent[parent[index]]
            index = parent[index]
        return index

    identities = {}
    for index, offer in enumerate(offers):
        keys = []
        if offer.external_id:
            keys.append(("source", offer.source_id, offer.external_id))
        if offer.origin_id and offer.origin_offer_id:
            keys.append(("origin", offer.origin_id, offer.origin_offer_id))
        if offer.url:
            keys.append(("url", offer.url))
        for key in keys:
            if key in identities:
                parent[root(index)] = root(identities[key])
            else:
                identities[key] = index
    groups = {}
    for index, offer in enumerate(offers):
        groups.setdefault(root(index), []).append(offer)
    selected, duplicates, conflicts = [], 0, 0
    for group in groups.values():
        latest_time = max(x.fetched_at for x in group)
        latest = [x for x in group if x.fetched_at == latest_time]
        facts = {
            (
                x.price,
                x.currency,
                x.availability,
                x.condition,
                x.seller_type,
                x.manufacturer,
                x.model,
                x.storage_gb,
                x.ram_gb,
                x.variant,
            )
            for x in latest
        }
        if len(facts) > 1:
            conflicts += len(group)
            continue
        selected.append(max(latest, key=lambda x: x.model_dump_json()))
        duplicates += len(group) - 1
    return selected, duplicates, conflicts
