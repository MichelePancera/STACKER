# STACK's own STACK-API image with one addition: each question's compiled form is
# kept between requests, as Moodle keeps it in its database, instead of compiled again
# on every call (compiled_cache/StackCompiledCache.php; PROJECT_LOG.md, 2026-11-02).
# The base image is named once, in docker-compose.yml (STACK_API_IMAGE).
ARG STACK_API_IMAGE
FROM ${STACK_API_IMAGE}
COPY compiled_cache/ /tmp/compiled_cache/
RUN php /tmp/compiled_cache/install.php && rm -rf /tmp/compiled_cache
