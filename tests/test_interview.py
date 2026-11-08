"""The creative interview: questions built from what the analysis found, defaults, and the
recipe section the answers become (pure Python, no UI)."""
import unittest

from krita_atelier.interview import questions as interview
from krita_atelier.vision.analyze import ReferenceAnalysis, normalize

FACE_AND_COLOR = normalize({
    "subjects": ["woman"], "faces": [{"description": "front-facing woman"}],
    "palette": ["#aa1122"], "lighting": "warm window light", "style": "photograph"})
OBJECTS = normalize({
    "subjects": ["cafe"], "objects": [{"name": "coffee cup"}, {"name": "chair"}],
    "background": "cafe interior", "pose": "sitting"})


def analyses():
    return [ReferenceAnalysis(FACE_AND_COLOR, "a.png"), ReferenceAnalysis(OBJECTS, "b.png")]


class BuildTest(unittest.TestCase):
    def test_one_checklist_per_reference_with_its_detected_aspects(self):
        qs = interview.build_interview(analyses(), "una mujer en un cafe")
        refs = [q for q in qs if q.kind == "checklist"]
        self.assertEqual([q.params["photo"] for q in refs], [1, 2])
        self.assertEqual(refs[0].options, ("subjects", "faces", "palette", "lighting", "style"))
        self.assertEqual(refs[1].options, ("subjects", "pose", "objects", "background"))
        self.assertEqual(refs[0].default, {aspect: True for aspect in refs[0].options})

    def test_color_and_finishing_are_always_asked(self):
        keys = [q.key for q in interview.build_interview(analyses(), "x")]
        self.assertEqual(keys[-2:], ["interview.color", "interview.finishing"])
        color = next(q for q in interview.build_interview(analyses(), "x") if q.key == "interview.color")
        self.assertEqual(color.options, ("full", "bw", "sepia", "per_object"))
        finishing = next(q for q in interview.build_interview(analyses(), "x")
                         if q.key == "interview.finishing")
        self.assertEqual(finishing.options, ("focus", "depth_of_field", "hdr", "grain", "vignette"))
        self.assertEqual(finishing.default, ())

    def test_per_object_color_only_when_objects_were_detected(self):
        qs = interview.build_interview([ReferenceAnalysis(OBJECTS)], "x")
        self.assertIn("per_object", next(q for q in qs if q.key == "interview.color").options)
        qs = interview.build_interview([ReferenceAnalysis(FACE_AND_COLOR)], "x")
        self.assertNotIn("per_object", next(q for q in qs if q.key == "interview.color").options)

    def test_prompt_hints_preselect_the_color(self):
        def color_default(prompt):
            qs = interview.build_interview(analyses(), prompt)
            return next(q for q in qs if q.key == "interview.color").default
        self.assertEqual(color_default("todo en blanco y negro menos las cartas rojas"), "bw")
        self.assertEqual(color_default("a black and white portrait"), "bw")
        self.assertEqual(color_default("un retrato en sepia"), "sepia")
        self.assertEqual(color_default("una mujer en un cafe"), "full")

    def test_no_references_means_only_the_general_questions(self):
        qs = interview.build_interview([], "un paisaje")
        self.assertEqual([q.key for q in qs], ["interview.color", "interview.finishing"])

    def test_reference_without_detected_aspects_is_skipped(self):
        qs = interview.build_interview([ReferenceAnalysis(normalize({}))], "x")
        self.assertFalse([q for q in qs if q.kind == "checklist"])


class AnswersTest(unittest.TestCase):
    def setUp(self):
        self.questions = interview.build_interview(analyses(), "una mujer en un cafe")

    def test_defaults_are_copied_and_valid(self):
        answers = interview.validate_answers(self.questions, {})
        self.assertEqual(answers["interview.color"], "full")
        self.assertEqual(answers["interview.finishing"], [])
        self.assertEqual(answers["interview.take_from#1"], {"subjects": True, "faces": True,
                                                           "palette": True, "lighting": True,
                                                           "style": True})
        answers["interview.take_from#1"]["faces"] = False
        self.assertTrue(self.questions[0].default["faces"])

    def test_unknown_key_or_option_raises(self):
        for answers in ({"interview.nope": 1},
                        {"interview.color": "neon"},
                        {"interview.finishing": ["bloom"]},
                        {"interview.take_from#1": {"pose": True}}):
            with self.assertRaises(ValueError, msg=answers):
                interview.validate_answers(self.questions, answers)

    def test_the_section_feeds_the_recipe(self):
        answers = interview.validate_answers(self.questions, {
            "interview.take_from#1": {"faces": True, "palette": True, "subjects": False,
                                      "lighting": False, "style": False},
            "interview.color": "bw",
            "interview.finishing": ["focus", "grain"],
        })
        self.assertEqual(interview.interview_section(self.questions, answers), {
            "references": [{"reference": 1, "take": ["faces", "palette"]},
                           {"reference": 2, "take": ["subjects", "pose", "objects", "background"]}],
            "color": "bw",
            "finishing": ["focus", "grain"],
        })


if __name__ == "__main__":
    unittest.main()
