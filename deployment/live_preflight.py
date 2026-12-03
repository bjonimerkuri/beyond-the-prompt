"""Administrator-only systemd preflight. Installs only the named gateway table."""
import os
import pwd
import stat
import subprocess
import tempfile
from pathlib import Path

from services.inference_gateway.live import CONFIG, RUNTIME, check_directory, load_approval

NFT = "/usr/sbin/nft"
TABLE = "btp_inventory_live"


def policy(uid, address):
    return f"""destroy table inet {TABLE}
table inet {TABLE} {{
  chain output {{
    type filter hook output priority 10; policy accept;
    meta skuid {uid} ip daddr {address} tcp dport 443 counter accept
    meta skuid {uid} counter reject
  }}
}}
"""


def main():
    if os.geteuid() != 0:
        raise SystemExit("Root is required for live preflight")
    deployment, _, digest = load_approval()
    if pwd.getpwnam("btp-gateway").pw_uid != deployment.gateway_uid:
        raise SystemExit("Gateway service account mismatch")
    info = (CONFIG / "provider-key").lstat()
    if (not stat.S_ISREG(info.st_mode) or info.st_uid != deployment.gateway_uid
            or stat.S_IMODE(info.st_mode) != 0o400):
        raise SystemExit("Credential ownership or mode invalid")
    parent = CONFIG.stat()
    if stat.S_IMODE(parent.st_mode) != 0o750:
        raise SystemExit("Credential directory must exclude other users")
    if deployment.api_uid != 0 and parent.st_gid in os.getgrouplist(
        pwd.getpwuid(deployment.api_uid).pw_name, pwd.getpwuid(deployment.api_uid).pw_gid,
    ):
        raise SystemExit("Research account must be outside the credential directory group")

    RUNTIME.mkdir(mode=0o755, exist_ok=True)
    check_directory(RUNTIME, 0, 0o022)
    (RUNTIME / "egress-verified").unlink(missing_ok=True)
    ipc_dir = RUNTIME / "ipc"
    ipc_dir.mkdir(mode=0o700, exist_ok=True)
    info = ipc_dir.lstat()
    if not stat.S_ISDIR(info.st_mode):
        raise SystemExit("Unsafe IPC directory")
    os.chown(ipc_dir, deployment.gateway_uid, deployment.socket_gid)
    os.chmod(ipc_dir, 0o2750)
    socket_path = ipc_dir / "inventory.sock"
    if socket_path.exists() or socket_path.is_symlink():
        if not stat.S_ISSOCK(socket_path.lstat().st_mode):
            raise SystemExit("Unexpected IPC path")
        socket_path.unlink()

    rules = policy(deployment.gateway_uid, deployment.address)
    subprocess.run([NFT, "-c", "-f", "-"], input=rules, text=True, check=True)
    subprocess.run([NFT, "-f", "-"], input=rules, text=True, check=True)
    subprocess.run([NFT, "list", "table", "inet", TABLE], check=True, stdout=subprocess.DEVNULL)
    boot = Path("/proc/sys/kernel/random/boot_id").read_text().strip()
    with tempfile.NamedTemporaryFile(mode="w", dir=RUNTIME, delete=False) as receipt:
        receipt.write(f"{boot} {digest}\n")
        os.fchmod(receipt.fileno(), 0o444)
    os.replace(receipt.name, RUNTIME / "egress-verified")


if __name__ == "__main__":
    main()
