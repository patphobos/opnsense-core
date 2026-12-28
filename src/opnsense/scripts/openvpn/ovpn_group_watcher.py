#!/usr/local/bin/python3
# SPDX-License-Identifier: BSD-2-Clause

import os
import socket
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
    path = '/var/run/ovpn_group.sock'
    with socket.socket(socket.AF_UNIX, socket.SOCK_DGRAM) as sock:
        try:
            os.unlink(path)
        except FileNotFoundError:
            pass
        mask = os.umask(0o177)
        sock.bind(path)
        os.umask(mask)
        update_groups()
        while True:
            sock.recv(1)
            # Bound the drain so continuous traffic cannot postpone the refresh.
            for _ in range(128):
                try:
                    sock.recv(1, socket.MSG_DONTWAIT)
                except BlockingIOError:
                    break
            time.sleep(2)
            update_groups()
