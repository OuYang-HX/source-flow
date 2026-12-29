"""Exercise the offline CWE reader with synthetic metadata and an optional local ZIP."""
import hashlib
import os
import tempfile
import unittest
from collections import Counter
from pathlib import Path
from unittest.mock import patch
from zipfile import ZipFile

from evaluation.cwe import taxonomy


_XML = """<Weakness_Catalog xmlns="http://cwe.mitre.org/cwe-8" Version="5.1">
  <Weaknesses>
    <Weakness ID="4" Name="Four" Status="Deprecated" Abstraction="Class" Structure="Simple"/>
    <Weakness ID="1" Name="One" Status="Draft" Abstraction="Base" Structure="Simple">
      <Related_Weaknesses>
        <Related_Weakness Nature="ChildOf" View_ID="1000" CWE_ID="3"/>
        <Related_Weakness Nature="ChildOf" View_ID="1000" CWE_ID="2"/>
        <Related_Weakness Nature="ChildOf" View_ID="1003" CWE_ID="4"/>
        <Related_Weakness Nature="PeerOf" View_ID="1000" CWE_ID="4"/>
      </Related_Weaknesses>
      <Detection_Methods>
        <Detection_Method><Method>Automated Static Analysis</Method></Detection_Method>
      </Detection_Methods>
    </Weakness>
    <Weakness ID="2" Name="Two" Status="Stable" Abstraction="Compound" Structure="Chain">
      <Detection_Methods>
        <Detection_Method><Method>Automated Static Analysis - Source Code</Method></Detection_Method>
        <Detection_Method><Method>Automated Static Analysis - Binary or Bytecode</Method></Detection_Method>
      </Detection_Methods>
    </Weakness>
    <Weakness ID="3" Name="Three" Status="Incomplete" Abstraction="Pillar" Structure="Simple">
      <Detection_Methods>
        <Detection_Method><Method>Automated Static Analysis - Binary or Bytecode</Method></Detection_Method>
        <Detection_Method><Method>Manual Static Analysis - Source Code</Method></Detection_Method>
      </Detection_Methods>
    </Weakness>
  </Weaknesses>
  <Groupings>
    <Grouping ID="10"><Relationships>
      <Has_Member View_ID="699" CWE_ID="1"/>
      <Has_Member View_ID="699" CWE_ID="11"/>
      <Has_Member View_ID="1194" CWE_ID="2"/>
      <Has_Member View_ID="1194" CWE_ID="3"/>
    </Relationships></Grouping>
    <Grouping ID="11"><Relationships>
      <Has_Member View_ID="699" CWE_ID="1"/>
      <Has_Member View_ID="699" CWE_ID="2"/>
    </Relationships></Grouping>
  </Groupings>
  <Views>
    <View ID="699"><Members><Has_Member View_ID="699" CWE_ID="10"/></Members></View>
    <View ID="1194"><Members><Has_Member View_ID="1194" CWE_ID="10"/></Members></View>
  </Views>
</Weakness_Catalog>"""


class TaxonomyTests(unittest.TestCase):
    def setUp(self):
        self.path = Path(self.enterContext(tempfile.TemporaryDirectory())) / "toy.zip"

    def load(self, xml=_XML, member="cwec_v5.1.xml"):
        with ZipFile(self.path, "w") as archive:
            archive.writestr(member, xml)
        digest = hashlib.sha256(self.path.read_bytes()).hexdigest()
        with patch.object(taxonomy, "CATALOG_SHA256", digest):
            return taxonomy.load_catalog(self.path)

    def test_verify_before_parsing_and_identify_the_expected_download(self):
        self.path.write_bytes(b"not a ZIP")
        with self.assertRaisesRegex(ValueError, "SHA-256") as error:
            taxonomy.load_catalog(self.path)
        message = str(error.exception)
        self.assertIn("https://cwe.mitre.org/data/xml/cwec_v5.1.xml.zip", message)
        self.assertIn(taxonomy.CATALOG_SHA256, message)

    def test_only_weaknesses_and_view_specific_membership(self):
        entries = self.load()
        self.assertEqual(list(entries), [1, 2, 3, 4])
        self.assertEqual(entries[1], taxonomy.Entry(
            1, "Draft", "Base", "Simple", True, False, True, (2, 3), "One",
        ))
        self.assertEqual(entries[2], taxonomy.Entry(
            2, "Stable", "Compound", "Chain", True, True, True, (), "Two", True,
        ))
        self.assertEqual(entries[3], taxonomy.Entry(
            3, "Incomplete", "Pillar", "Simple", False, True, False, (), "Three", True,
        ))
        self.assertEqual(entries[4], taxonomy.Entry(
            4, "Deprecated", "Class", "Simple", False, False, False, (), "Four",
        ))

    def test_reject_wrong_release_or_inconsistent_metadata(self):
        with self.assertRaisesRegex(ValueError, "cwec_v5.1.xml"):
            self.load(member="other.xml")
        for old, new in (
            ("cwe-8", "cwe-7"),
            ('Version="5.1"', 'Version="5.0"'),
            ('ID="4" Name="Four"', 'ID="3" Name="Four"'),
            ('View ID="699"', 'View ID="6999"'),
            ('View_ID="699" CWE_ID="11"', 'View_ID="699" CWE_ID="88"'),
            ('View_ID="1000" CWE_ID="2"', 'View_ID="1000" CWE_ID="88"'),
        ):
            with self.subTest(change=old), self.assertRaises(ValueError):
                self.load(_XML.replace(old, new))

    def test_language_classes_do_not_replace_named_examples(self):
        languages = """<Applicable_Platforms>
          <Language Class="Not Language-Specific"/><Language Name="Go"/>
          <Language Name="Python"/><Language Name="Go"/>
        </Applicable_Platforms>"""
        entries = self.load(_XML.replace("<Related_Weaknesses>", languages + "<Related_Weaknesses>"))
        self.assertTrue(entries[1].language_independent)
        self.assertEqual(entries[1].language_names, ("Go", "Python"))
        self.assertFalse(entries[2].language_independent)
        self.assertEqual(entries[2].language_classes, ())

    @unittest.skipUnless(os.environ.get("CWE_CATALOG_ZIP"), "set CWE_CATALOG_ZIP to the local CWE 5.1 ZIP")
    def test_official_catalog_and_view_exports(self):
        entries = taxonomy.load_catalog(Path(os.environ["CWE_CATALOG_ZIP"]))
        self.assertEqual(len(entries), 985)
        self.assertEqual(Counter(e.status for e in entries.values()), {
            "Incomplete": 499, "Draft": 432, "Deprecated": 28, "Stable": 26,
        })
        self.assertEqual(entries[476].parents, (710, 754))
        self.assertEqual(sum(e.static_analysis for e in entries.values()), 524)
        self.assertEqual(sum(e.binary_static_analysis for e in entries.values()), 34)
        self.assertFalse(entries[653].static_analysis)
        self.assertTrue(entries[653].binary_static_analysis)
        active = [e for e in entries.values() if e.status != "Deprecated"]
        broad = [e for e in active if e.language_independent]
        self.assertEqual((len(active), len(broad), sum(bool(e.language_names) for e in broad)),
                         (957, 770, 103))
        self.assertEqual(sum(not (e.language_names or e.language_classes) for e in active), 9)
        self.assertTrue(entries[78].language_independent)
        self.assertIn("Python", entries[78].language_names)
        self.assertFalse(entries[476].language_independent)

        # Fingerprints of the numeric ID columns in MITRE's 699.csv.zip and
        # 1194.csv.zip, independently exported for 5.1. Check exact membership.
        software = {n for n, entry in entries.items() if entry.software}
        hardware = {n for n, entry in entries.items() if entry.hardware}
        self.assertEqual((len(software), len(hardware), len(software & hardware)), (403, 112, 8))
        for members, expected in (
            (software, "6f799b759acc804128377322fd431075b3235797f8779682be2eb629eb06f82a"),
            (hardware, "c67e272e34b1d0d118c2d500020bc406ab86dcdb151e1f73d8fc50c2b96c19ec"),
        ):
            data = ",".join(map(str, sorted(members))).encode("ascii")
            self.assertEqual(hashlib.sha256(data).hexdigest(), expected)
