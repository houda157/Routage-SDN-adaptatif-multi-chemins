"""Start the controller without ryu-manager (OS-Ken 5 has no manager command).

    PYTHONPATH=. python -m sdn_mp.launch --variant B2            # manual run
    PYTHONPATH=. python -m sdn_mp.launch --config results/.../config.yaml --log .../controller.jsonl

Same thing ryu-manager does: parse options, load ofp_handler + our app, run forever.
"""
import argparse
import os

from sdn_mp.compat import hub

if hasattr(hub, "patch"):      # Ryu (eventlet). OS-Ken 5 uses native threads.
    hub.patch(thread=False)

from sdn_mp.compat import OFP_HANDLER, app_manager, cfg  # noqa: E402


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--variant", default=None, help="B0, ECMP, B1..B6 (ignored if --config is given)")
    ap.add_argument("--config", default=None, help="merged config file (run.py writes one per run)")
    ap.add_argument("--log", default=None, help="JSONL output file")
    ap.add_argument("--port", default="6653")
    a = ap.parse_args()
    if a.config:
        os.environ["SDN_CONFIG"] = a.config
        os.environ.pop("SDN_VARIANT", None)
    elif a.variant:
        os.environ["SDN_VARIANT"] = a.variant
    if a.log:
        os.environ["SDN_LOG"] = a.log

    import importlib
    importlib.import_module(OFP_HANDLER.rsplit(".", 1)[0] + ".controller")   # registers CLI opts
    cfg.CONF(args=["--ofp-tcp-listen-port", str(a.port)], project=OFP_HANDLER.split(".")[0])
    mgr = app_manager.AppManager.get_instance()
    mgr.load_apps([OFP_HANDLER, "sdn_mp.app"])
    services = mgr.instantiate_apps(**mgr.create_contexts())
    print(f"controller listening on {a.port}", flush=True)
    try:
        hub.joinall(services)
    finally:
        mgr.close()


if __name__ == "__main__":
    main()
