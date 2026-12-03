# FRRouting router with an SSH server, so it can be managed like real equipment.
FROM quay.io/frrouting/frr:10.2.1

# vtysh is the router CLI; listing it in /etc/shells lets it be a login shell.
RUN apk add --no-cache openssh-server \
    && echo /usr/bin/vtysh >> /etc/shells \
    && sed -i 's/^#\?PasswordAuthentication.*/PasswordAuthentication yes/' /etc/ssh/sshd_config

COPY daemons vtysh.conf /etc/frr/
COPY entrypoint.sh /usr/local/bin/lab-entrypoint

ENTRYPOINT ["/sbin/tini", "--", "/usr/local/bin/lab-entrypoint"]
