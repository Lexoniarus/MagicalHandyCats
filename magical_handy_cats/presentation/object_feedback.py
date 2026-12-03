"""Readable German feedback for actual identified object phases."""

from ..pet.food_catalog import DEFAULT_CATALOG

_LINES = {
    "object_notice": "Oh, was liegt denn da?",
    "object_approach": "Das schaue ich mir näher an.",
    "object_pick_up": "Mal vorsichtig mitnehmen.",
    "object_inspect": "Schnuppern und genau ansehen …",
    "object_recognized": "Jetzt erkenne ich es: {item}.",
    "object_unknown": "Was ist das wohl?",
    "object_want": "Das möchte ich haben.",
    "object_later": "Das hebe ich mir für später auf.",
    "object_put_down": "Hier lege ich es wieder ab.",
    "object_handover": "Für mich? Danke!",
    "object_offer": "Darf ich mir das anschauen?",
    "object_refuse": "Jetzt gerade lieber nicht.",
    "object_consider_known": "Das kenne ich schon.",
    "object_collect_wanted": "Davon nehme ich mir etwas.",
    "object_recall_food": "Da war doch noch etwas zu futtern.",
    "object_recall_drink": "Wo war noch das Wasser?",
    "object_recall_saved_food": "Mein aufgehobenes Futter!",
    "object_recall_saved_drink": "Da steht noch etwas zu trinken.",
    "object_consuming_food": "Mmmh, Futterpause.",
    "object_consuming_drink": "Eine kleine Trinkpause.",
    "object_finished_food": "Das war meine Portion.",
    "object_finished_drink": "Fertig getrunken.",
    "object_missing": "Hier war doch eben noch etwas.",
    "object_search": "Ich schaue noch einmal nach.",
    "object_found": "Da ist es ja wieder!",
    "object_place_missing": "An diesem Platz finde ich es nicht mehr.",
    "object_busy": "Einen Moment, ich bin noch beschäftigt.",
    "object_busy_search": "Ich suche gerade etwas.",
    "object_taken": "Oh, du hast es wieder genommen.",
    "object_request_return": "Bekomme ich es wieder?",
    "object_withheld": "Bitte nicht immer wieder wegziehen.",
    "object_returned": "Da ist es wieder. Danke.",
}


def format_object_feedback(event: str, identity: str | None) -> str:
    profile = DEFAULT_CATALOG.foods.get(identity or "")
    item = profile.display_name if profile else {
        "water": "Wasser", "horoscope_book": "ein Horoskopbuch",
    }.get(identity or "", "der Gegenstand")
    return _LINES.get(event, "Ich schaue mir den Gegenstand an.").format(item=item)
