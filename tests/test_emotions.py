"""Base mood owns overall feeling; complete Moodlet evidence remains available."""

import unittest
from dataclasses import replace

from magical_handy_cats.infrastructure.moodlet_codec import (
    decode_moodlets,
    encode_moodlets,
)
from magical_handy_cats.pet.emotions import EmotionalState, derive_emotional_state
from magical_handy_cats.pet.moodlet_catalog import MOODLET_CATALOG
from magical_handy_cats.pet.moodlets import (
    MoodletAttribution,
    MoodletEpisode,
    MoodletId,
    MoodletState,
)
from magical_handy_cats.pet.needs import (
    NeedCondition,
    NeedLevels,
    assess_need_conditions,
)

DEFINITIONS = MOODLET_CATALOG.definitions


def episode(key, level=1, instance=1, trigger=0):
    return MoodletEpisode(instance, key, level, 0, trigger, 7200)


def derive(*episodes, mood: float = 60):
    return derive_emotional_state(mood, episodes, definitions=DEFINITIONS)


class EmotionalCompositionTests(unittest.TestCase):
    def test_mixed_band_includes_both_exact_forty_sixty_edges(self):
        for good, bad in ((3, 2), (2, 3)):
            value = derive(
                episode(MoodletId.PRIDE, good), episode(MoodletId.POKING, bad, 2)
            )
            self.assertEqual(value.primary, EmotionalState.AMBIVALENT)
        value = derive(episode(MoodletId.PRIDE, 3), episode(MoodletId.GUARDED, 2, 2))
        self.assertEqual(value.primary, EmotionalState.PROUD)
        self.assertIn((DEFINITIONS[MoodletId.GUARDED].direction, 2), value.directions)
        value = derive(
            episode(MoodletId.PRIDE, 3), episode(MoodletId.CURSOR_FEAR, 2, 2)
        )
        self.assertEqual(value.primary, EmotionalState.RESERVED)

    def test_compounds_require_their_complete_composition_and_mood(self):
        joyful = episode(MoodletId.SHARED_PLAY, 2)
        safe = episode(MoodletId.TRUSTING, 2, 2)
        self.assertEqual(derive(joyful, safe, mood=70).primary, EmotionalState.CAREFREE)
        self.assertNotEqual(
            derive(joyful, safe, mood=69).primary, EmotionalState.CAREFREE
        )
        self.assertEqual(
            derive(joyful, safe, episode(MoodletId.POKING, 1, 3), mood=80).primary,
            EmotionalState.CHEERFUL,
        )
        self.assertNotEqual(
            derive(joyful, safe, episode(MoodletId.POKING, 2, 3), mood=80).primary,
            EmotionalState.CAREFREE,
        )
        self.assertEqual(
            derive(
                episode(MoodletId.OPTIMISTIC), episode(MoodletId.PRIDE, 1, 2)
            ).primary,
            EmotionalState.OPTIMISTIC,
        )
        self.assertEqual(
            derive(
                episode(MoodletId.UNCERTAIN), episode(MoodletId.POKING, 2, 2)
            ).primary,
            EmotionalState.TENSE,
        )
        self.assertEqual(len(EmotionalState), 17)

    def test_no_moodlets_use_exact_numeric_boundaries(self):
        for mood, state in (
            (0, EmotionalState.SUBDUED),
            (39.99, EmotionalState.SUBDUED),
            (40, EmotionalState.CALM),
            (69.99, EmotionalState.CALM),
            (70, EmotionalState.SATISFIED),
            (100, EmotionalState.SATISFIED),
        ):
            self.assertEqual(derive(mood=mood).primary, state)

    def test_every_family_retains_its_direction_without_owning_the_base_mood(self):
        self.assertEqual(set(DEFINITIONS), set(MoodletId))
        for key, definition in DEFINITIONS.items():
            value = derive(episode(key))
            self.assertEqual(value.primary, EmotionalState.CALM)
            self.assertEqual(value.directions, ((definition.direction, 1),))
            self.assertEqual(value.influences[0].cause, key)

    def test_all_active_intensities_participate_without_numeric_caps(self):
        positive = [
            episode(key, min(3, len(d.level_points)), i + 1)
            for i, (key, d) in enumerate(DEFINITIONS.items())
            if d.polarity == "positive"
        ]
        result = derive(*positive)
        self.assertEqual(len(result.influences), 12)
        self.assertEqual(result.positive_intensity, 34)
        self.assertEqual(sum(n for _, n in result.directions), 34)
        self.assertEqual(result.primary, EmotionalState.CHEERFUL)

    def test_equal_positive_negative_preserve_both_as_ambivalent(self):
        value = derive(episode(MoodletId.PRIDE, 2), episode(MoodletId.POKING, 2, 2))
        self.assertEqual(value.primary, EmotionalState.AMBIVALENT)
        self.assertEqual((value.positive_intensity, value.negative_intensity), (2, 2))
        self.assertEqual(len(value.directions), 2)

    def test_low_base_mood_keeps_negative_flavour_despite_four_positive_causes(self):
        keys = (
            MoodletId.FOOD_FULFILLED,
            MoodletId.SHARED_PLAY,
            MoodletId.CONNECTION,
            MoodletId.SECURE,
        )
        value = derive(
            *(episode(key, instance=i + 1) for i, key in enumerate(keys)),
            episode(MoodletId.POKING, 3, 5),
            mood=10,
        )
        self.assertEqual(value.primary, EmotionalState.IRRITATED)
        self.assertEqual(value.negative_intensity, 3)
        self.assertEqual(len(value.influences), 5)

    def test_direction_tie_uses_latest_cause_then_intensity_then_stable_order(self):
        pride = episode(MoodletId.PRIDE, 2, trigger=10)
        cheerful = episode(MoodletId.CHEERFUL, 2, 2, 20)
        self.assertEqual(derive(pride, cheerful).primary, EmotionalState.CHEERFUL)
        self.assertEqual(
            derive(replace(pride, last_trigger_at=20), cheerful).primary,
            EmotionalState.CHEERFUL,
        )
        causes = (
            episode(MoodletId.CONNECTION, 1, 3, 20),
            episode(MoodletId.SECURE, 1, 4, 20),
        )
        self.assertEqual(derive(pride, *causes).primary, EmotionalState.AFFECTIONATE)
        self.assertEqual(
            derive(replace(pride, last_trigger_at=20), *causes).primary,
            EmotionalState.PROUD,
        )

    def test_physical_conditions_coexist_without_becoming_emotional_labels(self):
        self.assertEqual(
            assess_need_conditions(NeedLevels(0, 0, 0, 0, 0, 0, 0)),
            frozenset(NeedCondition),
        )
        self.assertFalse(
            assess_need_conditions(NeedLevels(100, 100, 100, 100, 100, 100, 100))
        )
        self.assertEqual(
            derive(episode(MoodletId.PRIDE), mood=20).primary, EmotionalState.SUBDUED
        )

    def test_known_cause_attribution_survives_and_old_saves_do_not_invent_it(self):
        stored = MoodletState(
            0,
            2,
            (replace(episode(MoodletId.PRIDE), attribution=MoodletAttribution.USER),),
        )
        raw = encode_moodlets(stored)
        loaded = decode_moodlets(raw, 100)
        self.assertEqual(
            derive(*loaded.active).influences[0].attribution, MoodletAttribution.USER
        )
        del raw["active"][0]["attribution"]
        self.assertEqual(
            decode_moodlets(raw, 100).active[0].attribution, MoodletAttribution.UNKNOWN
        )
        raw["active"][0]["attribution"] = "invented"
        with self.assertRaises(ValueError):
            decode_moodlets(raw, 100)
