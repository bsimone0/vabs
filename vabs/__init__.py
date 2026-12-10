

def compat_env() -> None:
    """Il progetto si chiamava JARVIS: le variabili JARVIS_* (es. in un .env vecchio) valgono ancora come VABS_*."""
    import os
    for k, v in list(os.environ.items()):
        if k.startswith("JARVIS_") and "VABS_" + k[7:] not in os.environ:
            os.environ["VABS_" + k[7:]] = v


compat_env()
