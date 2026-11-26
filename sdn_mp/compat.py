"""Import OS-Ken (maintained fork of Ryu, same API) or Ryu.

Why OS-Ken first: Ryu 4.34 is unmaintained and does not start on Python >= 3.10
(eventlet 0.30.2 crashes on 3.10; newer eventlet removed ALREADY_HANDLED that Ryu imports).
Ubuntu 22.04 ships Python 3.10, so OS-Ken is the default. Ryu still works on Python 3.8.
"""
try:
    from os_ken import cfg
    from os_ken.base import app_manager
    from os_ken.controller import ofp_event
    from os_ken.controller.handler import CONFIG_DISPATCHER, MAIN_DISPATCHER, DEAD_DISPATCHER, set_ev_cls
    from os_ken.lib import hub
    from os_ken.lib.packet import ether_types, ethernet, ipv4, packet, tcp, udp
    from os_ken.ofproto import ofproto_v1_3
    BaseApp = app_manager.OSKenApp
    FRAMEWORK = "os_ken"
except ImportError:  # pragma: no cover
    from ryu import cfg
    from ryu.base import app_manager
    from ryu.controller import ofp_event
    from ryu.controller.handler import CONFIG_DISPATCHER, MAIN_DISPATCHER, DEAD_DISPATCHER, set_ev_cls
    from ryu.lib import hub
    from ryu.lib.packet import ether_types, ethernet, ipv4, packet, tcp, udp
    from ryu.ofproto import ofproto_v1_3
    BaseApp = app_manager.RyuApp
    FRAMEWORK = "ryu"

OFP_HANDLER = f"{FRAMEWORK}.controller.ofp_handler"
