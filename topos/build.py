"""Build a Mininet network from a topology YAML (owner: M4). Linux + root only.

    sudo python3 -m topos.build --check          # start T1, ping all hosts, stop
    sudo python3 -m topos.build --cli            # start T1 and open the Mininet CLI
    sudo python3 -m topos.build --topo topos/t2.yaml --check   # same for T2 (Abilene)

The controller must be running first (ryu-manager ... sdn_mp/app.py) unless --check.
"""
import argparse
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from mininet.cli import CLI                      # noqa: E402
from mininet.link import TCLink                  # noqa: E402
from mininet.log import setLogLevel              # noqa: E402
from mininet.net import Mininet                  # noqa: E402
from mininet.node import OVSSwitch, RemoteController  # noqa: E402
from mininet.topo import Topo                    # noqa: E402

from sdn_mp.topo import Topology                 # noqa: E402


class YamlTopo(Topo):
    def build(self, model, server_bw=None):
        for name, s in model.switches.items():
            self.addSwitch(name, dpid=f"{s['dpid']:016x}", protocols="OpenFlow13")
        hl = model.host_link
        for name, h in model.hosts.items():
            self.addHost(name, ip=f"{h['ip']}/24", mac=h["mac"])
            bw = server_bw if (h["role"] == "server" and server_bw) else hl["bw_mbps"]
            self.addLink(name, h["switch"], port2=h["port"], cls=TCLink,
                         bw=bw, delay=f"{hl['delay_ms']}ms")
        for l in model.raw_links:
            self.addLink(l["a"], l["b"], port1=l["a_port"], port2=l["b_port"], cls=TCLink,
                         bw=l["bw_mbps"], delay=f"{l['delay_ms']}ms", max_queue_size=100)


def build_net(topo_file="topos/t1.yaml", controller_port=6653, server_bw=None):
    model = Topology(topo_file)
    net = Mininet(topo=YamlTopo(model, server_bw=server_bw), switch=OVSSwitch, link=TCLink,
                  controller=None, autoSetMacs=False, autoStaticArp=False, build=True)
    net.addController("c0", controller=RemoteController, ip="127.0.0.1", port=controller_port)
    return net, model


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--topo", default="topos/t1.yaml")
    ap.add_argument("--check", action="store_true", help="ping all hosts and exit")
    ap.add_argument("--cli", action="store_true")
    ap.add_argument("--server-bw", type=float, default=None)
    a = ap.parse_args()
    setLogLevel("info")
    net, _ = build_net(a.topo, server_bw=a.server_bw)
    net.start()
    net.staticArp()          # REQUIRED: the controller drops ARP
    if a.check:
        loss = net.pingAll(timeout=2)
        net.stop()
        sys.exit(0 if loss == 0 else 1)
    CLI(net)
    net.stop()


if __name__ == "__main__":
    main()
