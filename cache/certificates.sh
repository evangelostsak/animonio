#!/bin/sh
set -eu
umask 077

store=/var/cache/animonio
tls="$store/tls"
hosts=/etc/animonio-cache/hosts.txt

install -d -o nginx -g nginx -m 0700 "$store/store"
install -d -m 0700 "$tls"

if [ ! -s "$tls/authority.crt" ]; then
  openssl genpkey -quiet -algorithm EC -pkeyopt ec_paramgen_curve:P-256 -out "$tls/authority.key"
  openssl req -x509 -new -key "$tls/authority.key" -days 3650 -subj "/CN=animonio-cache authority" \
    -addext "basicConstraints=critical,CA:TRUE,pathlen:0" \
    -addext "keyUsage=critical,keyCertSign,cRLSign" \
    -out "$tls/authority.crt"
fi

names="$(sed 's/^/DNS:/' "$hosts" | paste -s -d , -)"
openssl genpkey -quiet -algorithm EC -pkeyopt ec_paramgen_curve:P-256 -out "$tls/server.key"
openssl req -new -key "$tls/server.key" -subj "/CN=animonio-cache" -out "$tls/server.csr"
printf '%s\n' "basicConstraints=critical,CA:FALSE" "keyUsage=critical,digitalSignature" \
  "extendedKeyUsage=serverAuth" "subjectAltName=$names" > "$tls/server.ext"
openssl x509 -req -in "$tls/server.csr" -CA "$tls/authority.crt" -CAkey "$tls/authority.key" \
  -set_serial "0x$(openssl rand -hex 16)" -days 397 -extfile "$tls/server.ext" -out "$tls/server.crt"
cat /etc/ssl/certs/ca-certificates.crt "$tls/authority.crt" > "$tls/certificates.crt"
