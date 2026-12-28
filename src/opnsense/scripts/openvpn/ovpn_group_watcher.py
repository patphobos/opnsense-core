#!/usr/local/bin/python3
# SPDX-License-Identifier: BSD-2-Clause

import pathlib
import subprocess
import time
import xml.etree.ElementTree as ET


def update_groups():
    try:
        tables = ET.parse('/usr/local/etc/filter_tables.conf')
        if not any(table.findtext('address') for table in tables.findall("table[type='authgroup']")):
            return
    except (OSError, ET.ParseError):
        pass
    subprocess.run(['/usr/local/opnsense/scripts/filter/update_tables.py', '--types', 'authgroup', '--wait'])


if __name__ == '__main__':
    marker = pathlib.Path('/var/run/ovpn_group.pending')
    update_groups()
    while True:
        try:
            # Claim the batch before reading status. Later events create a new marker.
            marker.unlink()
        except FileNotFoundError:
            time.sleep(1)
            continue
        time.sleep(2)
        update_groups()
