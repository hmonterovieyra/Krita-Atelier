"""Headless check (run with scripts/krita-headless.sh): the plugin imports inside Krita
and registers its docker factory. Writes 'OK' or the traceback to $ATELIER_RESULT."""
import os
import traceback


def __main__(args):
    out = os.environ.get("ATELIER_RESULT", "/tmp/atelier_result.txt")
    try:
        import krita_atelier
        from krita_atelier.ui import docker

        assert krita_atelier.krita is not None, "krita module not detected"
        assert docker.DOCKER_ID == "krita_atelier_docker"
        result = "OK " + krita_atelier.__version__
    except Exception:
        result = "FAIL\n" + traceback.format_exc()
    with open(out, "w") as f:
        f.write(result)
