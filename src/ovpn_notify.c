/* SPDX-License-Identifier: BSD-2-Clause */

#include <sys/socket.h>
#include <sys/un.h>

int
main(void)
{
	const struct sockaddr_un addr = {
		.sun_family = AF_UNIX,
		.sun_path = "/var/run/ovpn_group.sock",
	};
	int fd;

	/* A missed notification must not prevent OpenVPN from learning a route. */
	fd = socket(AF_UNIX, SOCK_DGRAM | SOCK_NONBLOCK, 0);
	if (fd != -1)
		(void)sendto(fd, "1", 1, 0, (const struct sockaddr *)&addr, sizeof(addr));
	return (0);
}
