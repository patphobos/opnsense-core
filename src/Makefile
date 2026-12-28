TREES=		bin etc libexec man opnsense root sbin www
ROOT=		/usr/local
ROOT_man=	/usr/local/share
ROOT_root=	/

EXTRAS=		bootstrap
TREES_bootstrap=etc/pkg

.include "../Mk/core.mk"

install:
	${CC} ${CFLAGS} -o ${DESTDIR}${ROOT}/libexec/ovpn_notify ${.CURDIR}/ovpn_notify.c

plist:
	@echo ${ROOT}/libexec/ovpn_notify
