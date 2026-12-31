# STACK whole and small, for a lecturer's own computer: STACK's own API and Maxima in one Linux (135 MB to download, 492 MB on disk), with what
# they need to run and nothing they were built with (Moodle, git history, compilers: 2 GB in the two images we use in Docker).
# desktop: exported as one file, which the app gives to WSL (agents/local_stack.py). Same versions as stack-api/.
ARG STACK_API_IMAGE=stack-agents/stackapi:2026062900-compiled-cache
ARG MAXIMA_IMAGE=mathinstitut/goemaxima:2026062900-latest
FROM ${STACK_API_IMAGE} AS api
RUN cd /srv/stack && rm -rf .git dev samplequestions tests doc jmeter backup .github

FROM ${MAXIMA_IMAGE} AS maxima
USER root
# Its port is written in the program: 8080, which half of the world's software wants. The build stops if it isn't there exactly once.
RUN test "$(grep -abo ':8080' /opt/maxima/bin/goweb | wc -l)" = 1 && LC_ALL=C sed -i 's/:8080/:3191/' /opt/maxima/bin/goweb \
 && rm -rf /usr/local/share/maxima/*/doc /usr/local/share/maxima/*/tests /usr/local/share/maxima/*/src /usr/local/share/maxima/*/xmaxima

FROM debian:trixie-slim
RUN apt-get update \
 && apt-get install -y --no-install-recommends ca-certificates apache2 libapache2-mod-php8.4 php8.4-mbstring php8.4-xml php8.4-yaml php8.4-intl php8.4-curl php8.4-zip gnuplot-nox \
 && a2enmod rewrite actions \
 && rm -rf /var/lib/apt/lists/* /usr/share/doc/* /usr/share/man/* /usr/share/locale/* \
 && for n in $(seq 1 32); do useradd -M "maxima-$n"; done && useradd -M goemaxima-nobody
COPY --from=api /srv/stack /srv/stack
COPY --from=maxima /opt/maxima /opt/maxima
COPY --from=maxima /usr/local/share/maxima /usr/local/share/maxima
COPY --from=maxima /usr/lib/libmaximafork.so /usr/lib/libmaximafork.so
COPY opcache.ini /etc/php/8.4/apache2/conf.d/99-stack.ini
COPY site.conf /etc/apache2/sites-available/000-default.conf
COPY start.sh /usr/local/bin/stack-start
RUN chmod +x /usr/local/bin/stack-start && mkdir -p /var/data/api/stack/plots /var/data/api/stack/logs /var/data/api/stack/tmp && chmod -R 777 /var/data/api
CMD ["stack-start"]
