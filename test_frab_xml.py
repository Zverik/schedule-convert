import unittest
from datetime import datetime, timedelta, timezone

from schedule_convert.exporters.frab_xml import to_timestamp
from schedule_convert.importers.frab_xml import find_timezone
from schedule_convert.model import SimpleTZ


class FrabTimestampTest(unittest.TestCase):
    def test_offset_survives_export_and_import(self):
        for minutes, suffix in ((120, '+02:00'), (-210, '-03:30'), (0, 'Z')):
            with self.subTest(minutes=minutes):
                offset = timedelta(minutes=minutes)
                start = datetime(2026, 6, 10, 10, tzinfo=timezone(offset))
                stamp = to_timestamp(start)
                self.assertEqual(stamp, '2026-06-10T10:00:00' + suffix)
                self.assertEqual(find_timezone(stamp).utcoffset(None), offset)

    def test_existing_timestamp_formats(self):
        start = datetime(2026, 6, 10, 10, microsecond=123456)
        self.assertEqual(to_timestamp(start), '2026-06-10T10:00:00')
        self.assertEqual(to_timestamp(start.replace(tzinfo=SimpleTZ('+05'))),
                         '2026-06-10T10:00:00+05:00')
