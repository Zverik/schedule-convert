import os
import subprocess
import sys
import tempfile
import unittest
import xml.etree.ElementTree as ET
from pathlib import Path


class OutputTests(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.root = Path(directory.name)
        self.conf = self.root / 'conference.ini'
        self.conf.write_text('title=Demo\nslug=demo\nurl=https://example.org\n',
                             encoding='utf-8')
        self.events = self.root / 'events.csv'
        self.events.write_text('day,room,title,start,duration,speaker\n'
                               '2026-01-10,Main,Café,10:15,30,Ada\n', encoding='utf-8')

    def convert(self, *args, stdout=subprocess.PIPE):
        return subprocess.run(
            [sys.executable, '-m', 'schedule_convert.run', str(self.conf),
             str(self.events)] + list(args), stdout=stdout, stderr=subprocess.PIPE)

    def test_default_xml(self):
        result = self.convert()
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(ET.fromstring(result.stdout).findtext('.//event/title'), 'Café')

    def test_multiple_files(self):
        xml = self.root / 'program.xml'
        ics = self.root / 'calendar.ics'
        result = self.convert('-f', 'xml', '-o', str(xml),
                              '--format', 'ical', '--output', str(ics))
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(result.stdout, b'')
        self.assertTrue(xml.read_bytes())
        self.assertEqual(ET.parse(str(xml)).findtext('.//event/title'), 'Café')
        self.assertIn('SUMMARY:Café', ics.read_text(encoding='utf-8'))

    def test_one_output_on_stdout(self):
        xml = self.root / 'program.xml'
        result = self.convert('-f', 'ical', '-o', '-', '-f', 'xml', '-o', str(xml))
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn(b'BEGIN:VCALENDAR', result.stdout)
        self.assertEqual(ET.parse(str(xml)).getroot().tag, 'schedule')

    def test_redirected_stdout_is_not_also_a_destination(self):
        dest = self.root / 'redirected'
        with dest.open('wb') as stream:
            result = self.convert('-f', 'xml', '-o', '-', '-f', 'ical',
                                  '-o', str(dest), stdout=stream)
        self.assertEqual(result.returncode, 2, result.stderr)
        self.assertEqual(dest.read_bytes(), b'')

    def test_invalid_pairs_do_not_truncate_files(self):
        dest = self.root / 'existing'
        path = str(dest)
        alias = self.root / 'alias'
        dest.write_bytes(b'keep')
        os.link(path, str(alias))
        for args in [
            ['-f', 'xml', '-o', path, '-f', 'ical'],
            ['-o', path, '-o', '-'],
            ['-f', 'xml', '-o', path, '-f', 'ical', '-o', path],
            ['-f', 'xml', '-o', path, '-f', 'ical', '-o', str(alias)],
            ['-f', 'xml', '-o', path, '-f', 'ical', '-o', str(self.root)],
            ['-f', 'xml', '-o', path, '-f', 'ical', '-o', str(self.conf / 'file')],
            ['-f', 'xml', '-o', path, '-f', 'ical', '-o', str(self.root / 'absent' / 'file')],
            ['-f', 'xml', '-o', path, '-f', 'ical', '-o', str(self.root / 'new'),
             '-l', str(self.root), 'https://example.org/program'],
            ['-f', 'xml', '-o', path, '-f', 'invalid', '-o', '-'],
            ['-f', 'xml', '-o', '-', '-f', 'ical', '-o', '-'],
            ['-f', 'xml', '-o', path, '-f', 'ical', '-o', str(self.events)],
        ]:
            with self.subTest(args=args):
                dest.write_bytes(b'keep')
                before = self.events.read_bytes()
                result = self.convert(*args)
                self.assertEqual(result.returncode, 2, result.stderr)
                self.assertEqual(result.stdout, b'')
                self.assertEqual(dest.read_bytes(), b'keep')
                self.assertEqual(self.events.read_bytes(), before)
