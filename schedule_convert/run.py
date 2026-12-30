import argparse
import io
import logging
import os
import stat
import sys
from contextlib import ExitStack
from .model import SimpleTZ
from .importers import importers
from .exporters import exporters
from .landing import make_schedule_name, make_landing_page


def write_outputs(schedule, formats, outputs, input_ids):
    used = set(input_ids)
    with ExitStack() as stack:
        targets = []
        # Open every destination without truncating it. Different names
        # (or redirected stdout) may refer to the same file.
        for path in outputs:
            if path == '-':
                stream = sys.stdout
            else:
                stream = stack.enter_context(open(path, 'a', encoding='utf-8'))
            try:
                info = os.fstat(stream.fileno())
                key = info.st_dev, info.st_ino
                regular = stat.S_ISREG(info.st_mode)
            except io.UnsupportedOperation:
                # Captured stdout may be an in-memory stream.
                key, regular = stream, False
            if key in used:
                raise ValueError('output used more than once or also used as input: ' + path)
            used.add(key)
            targets.append((stream, regular))

        for fmt, (stream, regular) in zip(formats, targets):
            if stream is not sys.stdout and regular:
                stream.seek(0)
                stream.truncate()
            exporters[fmt].write(stream, schedule)


def main():
    parser = argparse.ArgumentParser(description='Convert a schedule to one or more formats')
    parser.add_argument('input', nargs='+', type=argparse.FileType('rb'),
                        help='Input file, one or more')
    parser.add_argument('-z', '--tz', help='Override timezone (as +NN/-NN or pNN/mNN)')
    parser.add_argument('-o', '--output', action='append',
                        help='Output file or - for stdout, in the same order as -f')
    parser.add_argument('-f', '--format', action='append', choices=sorted(exporters),
                        help='Output format (default=xml); repeat with -o for each file')
    parser.add_argument('-l', '--landing', nargs=2, help='Generate landing page with QR codes; '
                        'specify an output path and a base URL for schedules, '
                        'e.g. -l output http://conf.ru/schedule. Needs input: also '
                        'generates schedules')
    options = parser.parse_args()

    formats = options.format or ['xml']
    outputs = options.output or ['-']
    if len(formats) != len(outputs):
        parser.error('specify one -o per -f when requesting multiple outputs')
    if options.landing and len(outputs) > 1:
        parser.error('cannot combine multiple outputs with --landing')

    logging.basicConfig(level=logging.INFO, format='%(message)s')

    input_ids = set()
    schedule = None
    for i in options.input:
        info = os.fstat(i.fileno())
        input_ids.add((info.st_dev, info.st_ino))
        head = i.read(5000)
        i.seek(0)
        try:
            head = head.decode()
        except UnicodeDecodeError:
            head = head.decode('latin-1')
        conf = None
        for imp in importers:
            if imp.check(head):
                conf = imp.parse(i)
                if options.tz:
                    conf.timezone = SimpleTZ(options.tz)
                conf.prepare()
        if conf is None:
            logging.error('Error: could not determine format for %s', i.name)
        elif schedule is None:
            if conf.needs_data:
                logging.error('Cannot instantiate the schedule, it needs base data like title')
            else:
                schedule = conf
        else:
            schedule.merge(conf)

    if schedule is None:
        logging.warning('No schedule to export')
    elif schedule.is_empty():
        logging.warning('Schedule is empty')
    else:
        if options.landing:
            for fmt in ('xml', 'ical'):
                exp = exporters[fmt]
                with open(make_schedule_name(*options.landing, ext=exp.extension), 'w',
                          encoding='utf-8') as f:
                    exp.write(f, schedule)
            make_landing_page(schedule, *options.landing)
        else:
            try:
                write_outputs(schedule, formats, outputs, input_ids)
            except (OSError, ValueError) as error:
                parser.error(str(error))


if __name__ == '__main__':
    main()
