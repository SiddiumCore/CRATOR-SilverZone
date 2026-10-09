"""Process-local verified rights. Spawned entry points initialise independently."""

from src.build_info import licensing_enforced

_manager = None
_demo_mark = False


def configure(manager):
    global _manager, _demo_mark
    if not licensing_enforced():
        return
    from src.engine.template_documents import TemplateLocked, register_codec
    from .fingerprint import matches
    from .template_codec import LeaseTemplateCodec

    _manager = manager
    lease = manager._lease
    trusted = lease is not None and manager._fp is not None and matches(lease["fp"], manager._fp["fp"])
    _demo_mark = bool(manager.enforced and trusted and lease["type"] == "demo" and lease["features"].get("watermark"))
    codec = LeaseTemplateCodec(None)
    if trusted and lease.get("templateKey"):
        try:
            codec = LeaseTemplateCodec.from_lease(lease, protected=manager.status()["state"] != "licensed")
        except TemplateLocked:
            pass
    manager._template_codec = codec
    register_codec(codec)


def process_manager():
    global _manager
    if _manager is None:
        from .manager import LicenceManager

        manager = LicenceManager()
        manager.load_local()
        _manager = manager
    return _manager


def demo_mark_active() -> bool:
    return _demo_mark and licensing_enforced()


def require_evaluation(output_dir):
    if licensing_enforced():
        from .demo import require_batch

        require_batch(process_manager(), output_dir)
