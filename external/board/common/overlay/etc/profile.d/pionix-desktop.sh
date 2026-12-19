# Pionix OS: start the Pionix Desktop after the automatic login on tty1.
# Disable with any of: a file /boot/pionix-nogui, "pionix.nogui" in
# /boot/cmdline.txt, or DESKTOP=no in /etc/pionix/desktop.conf.
# Press Ctrl+C during the 2-second countdown to stay in the text console.
if [ "$(id -u)" != 0 ] && [ -z "${WAYLAND_DISPLAY}" ] && [ "$(tty 2>/dev/null)" = /dev/tty1 ] \
	&& [ -z "${PIONIX_DESKTOP_STARTED}" ] && command -v pionix-session >/dev/null 2>&1; then
	PIONIX_DESKTOP_STARTED=1
	export PIONIX_DESKTOP_STARTED
	DESKTOP=yes
	[ -r /etc/pionix/desktop.conf ] && . /etc/pionix/desktop.conf
	if [ -e /boot/pionix-nogui ] || grep -qw pionix.nogui /proc/cmdline 2>/dev/null; then
		DESKTOP=no
	fi
	if [ "${DESKTOP}" = yes ]; then
		echo "Pionix: iniciando a área de trabalho... (Ctrl+C para ficar no terminal)"
		pionix_skip=
		trap 'pionix_skip=1' INT
		sleep 2
		trap - INT
		if [ -z "${pionix_skip}" ]; then
			pionix-session
			echo "Pionix: sessão gráfica encerrada. Digite 'pionix-session' para voltar à área de trabalho."
		fi
		unset pionix_skip
	else
		echo "Pionix: área de trabalho desativada (texto). Para iniciar: pionix-session"
	fi
fi
