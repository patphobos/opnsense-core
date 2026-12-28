#!/bin/sh

# OpenVPN passes the operation, address and common name as arguments.
true > /var/run/ovpn_group.pending
exit 0
