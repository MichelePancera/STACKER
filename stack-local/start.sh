#!/bin/sh
# Maxima's server, then STACK's API, on this computer only. The pictures of the last time are thrown away: they only grow.
export STACK_PORT="${STACK_PORT:-3190}" MAXIMA_URL="http://127.0.0.1:3191/maxima"
export GOEMAXIMA_LIB_PATH=/opt/maxima/assets/maximalocal.mac GOEMAXIMA_NUSER=32 GOEMAXIMA_QUEUE_LEN=32 LANG=C.UTF-8
export TMP=/opt/maxima/tmp PLOT=/opt/maxima/plot
rm -rf /var/data/api/stack/plots/* /opt/maxima/tmp/*
echo "Listen ${STACK_LISTEN:-127.0.0.1}:$STACK_PORT" > /etc/apache2/ports.conf
/opt/maxima/bin/goweb /opt/maxima/bin/maxima-optimised &
. /etc/apache2/envvars
mkdir -p "$APACHE_RUN_DIR" "$APACHE_LOG_DIR"
rm -f "$APACHE_PID_FILE"
exec apache2 -DFOREGROUND
