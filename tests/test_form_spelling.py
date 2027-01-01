from unittest import TestCase

from evaluation.quality import form_spelling


class FormSpelling(TestCase):
    def test_public_transport_and_unchanged_control(self):
        for result in form_spelling.observations().values():
            self.assertEqual(result["default"],dict(Y=6,U=204))
            self.assertEqual(result["lost"],0)
            self.assertEqual(result["common"],dict(Y=210))
            self.assertEqual(result["perLanguage"],{lang:dict(Y=35) for lang in form_spelling.LANGS})
