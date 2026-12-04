# The sandbox where an agent's Python runs (agents/python_sandbox.py, 2026-12-02): Python and SymPy,
# nothing else. agents/python_sandbox.py builds it the first time it is needed and runs every script in a
# fresh container with no network, a read-only disk, no privileges and limits on memory, CPU, processes
# and time. Changing this file or harness.py changes the image's tag, so the next run builds it again.
FROM python:3.12-slim
RUN pip install --no-cache-dir sympy==1.14.0
COPY harness.py /sandbox/harness.py
USER 65534:65534
ENV PYTHONHASHSEED=0 PYTHONDONTWRITEBYTECODE=1
ENTRYPOINT ["python", "-I", "/sandbox/harness.py"]
