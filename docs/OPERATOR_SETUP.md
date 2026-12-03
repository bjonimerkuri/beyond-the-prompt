# Operator setup and isolation rehearsal

## Host findings

The workspace host runs Ubuntu 24.04.5, Linux 7.0.0-44 and systemd. The project runs as UID 1000. Both effective and permitted capabilities are zero. `sudo -n -l` requires a password, and `nft list ruleset` fails with permission denied. `unshare -Urn` can create an empty user/network namespace with loopback down and no routes. Capabilities there apply only to that namespace.

The missing authority is host administrative access to create a system account and set ownership, to load persistent firewall policy using host `CAP_NET_ADMIN`, and to manage the system service configuration. For a manually scoped capability arrangement, changing file owners needs `CAP_CHOWN` and switching identities needs `CAP_SETUID` and `CAP_SETGID`. Use an administrator session instead of granting these capabilities to the application. This milestone used neither elevated execution nor real credentials.

## Prerequisites and sequence

Use an administrator-controlled Linux host or disposable local Ubuntu VM with systemd, nftables, libseccomp, a synchronized UTC clock, and an application checkout writable only by trusted developers. Keep the API, worker and frontend on their regular user identity. The following commands are for the authorized administrator to rehearse. Use a fresh account and a dummy secret. Abort if the account, directory or firewall table names already exist. [Ubuntu systemd service sandboxing](https://manpages.ubuntu.com/manpages/noble/man5/systemd.exec.5.html)

### 1. Create and verify the credential boundary

Replace `LAB_USER` with the ordinary account running the API and worker. Run the following from an authorized terminal on the intended deployment host.

```bash
LAB_USER=bjoni
getent passwd btp-gateway
sudo test ! -e /etc/btp-gateway
sudo useradd --system --user-group --no-create-home --shell /usr/sbin/nologin btp-gateway
sudo install -d -o root -g btp-gateway -m 0710 /etc/btp-gateway
printf '%s\n' synthetic-readiness-probe | sudo install -o btp-gateway -g btp-gateway -m 0400 /dev/stdin /etc/btp-gateway/provider-key
sudo stat -c '%U %G %a %F' /etc/btp-gateway/provider-key
sudo -u btp-gateway test -r /etc/btp-gateway/provider-key
sudo -u "$LAB_USER" test ! -r /etc/btp-gateway/provider-key
```

The initial lookup should return no entry. The final two `test` commands should exit zero without printing the file. The stat output should be `btp-gateway btp-gateway 400 regular file`. The parent directory is administrator-owned. Install a live key only after release review and operator approval, through a protected input provided by the host secret facility. Keep it out of the API, worker, frontend, source tree, shell history and journal. Configure `BTP_OPENROUTER_KEY_FILE` exclusively in the eventual gateway service.

### 2. Rehearse destination-constrained egress

Use a UID-specific nftables table, plus the client's fixed HTTPS URL, TLS hostname validation and disabled redirects/proxies. The kernel controls destination address and port. TLS and the fixed adapter enforce the application hostname and path. The example uses a documentation-only IPv4 address. Keep the rehearsal offline and use no real endpoint or credential.

```bash
GW_UID=$(id -u btp-gateway)
APPROVED_IPV4=192.0.2.10
sudo nft list table inet btp_gateway_guard
rules=$(mktemp)
cat >"$rules" <<EOF_RULES
table inet btp_gateway_guard {
  chain output {
    type filter hook output priority 10; policy accept;
    meta skuid $GW_UID ip daddr $APPROVED_IPV4 tcp dport 443 counter accept
    meta skuid $GW_UID counter reject
  }
}
EOF_RULES
sudo nft -c -f "$rules"
sudo nft -f "$rules"
sudo nft list table inet btp_gateway_guard
sudo -u btp-gateway python3 -c 'import socket; socket.create_connection(("192.0.2.11", 443), 2)'
sudo nft list table inet btp_gateway_guard
rm -f "$rules"
```

The initial table lookup should fail because the name is unused. Syntax check and installation should succeed. The connection should fail and the reject counter should increase. The rule denies DNS, IPv6, other ports, and other IPv4 destinations for that UID. Verify the positive branch in a disconnected VM. Attach the documentation address to loopback, then run an inert listener in one terminal and the UID-scoped probes in a second.

```bash
sudo ip address add 192.0.2.10/32 dev lo
sudo python3 -c 'import socket; s = socket.socket(); s.bind(("192.0.2.10", 443)); s.listen(1); conn, _ = s.accept(); conn.close(); s.close()'
```

```bash
sudo -u btp-gateway python3 -c 'import socket; socket.create_connection(("192.0.2.10", 443), 2).close()'
sudo -u btp-gateway python3 -c 'import socket; socket.create_connection(("192.0.2.10", 444), 2)'
sudo nft list table inet btp_gateway_guard
sudo ip address del 192.0.2.10/32 dev lo
```

Expected results are success on 443, failure on 444 and increases in the corresponding counters. Verify that the service cannot delegate traffic to a local forwarding socket or inherit a pre-opened network descriptor.

For a future authorized deployment, review the provider hostname-to-address mapping out of band. Supply a root-owned host mapping mounted for the gateway service only. Avoid unrestricted runtime DNS. A shared CDN IP alone is insufficient to establish hostname isolation. Require TLS hostname checks and only the fixed endpoint in the adapter. If address rotation or hosting prevents a supported pin, keep egress closed pending a reviewed deployment policy.

Load the reviewed nftables rules through the host's existing persistent firewall configuration. Validate its complete configuration before reboot and confirm the table and counters after reboot. Bind gateway startup to successful firewall activation and a fail-closed check for the expected UID and rules. For the future system service, use `User=btp-gateway`, `Group=btp-gateway`, `NoNewPrivileges=yes`, `CapabilityBoundingSet=`, `ProtectSystem=strict`, `ProtectHome=yes`, and a minimal read-only filesystem view and Unix socket allowlist. Verify the effective service properties and loaded rules before launch.

### 3. Verify the rehearsal result

Keep this rehearsal disconnected. An actual smoke test uses the separate service and ledger below, with a root-approved address and TLS hostname validation. Keep gateway credentials and accounting storage separate from research storage.

### Rollback

Keep the network policy active until the gateway process has stopped and account credential material has been revoked or securely removed. Reconcile any real reservations before archiving a live ledger. On the rehearsal host, remove only the files and policy created above.

```bash
sudo rm /etc/btp-gateway/provider-key
sudo rmdir /etc/btp-gateway
sudo nft delete table inet btp_gateway_guard
sudo userdel btp-gateway
```

Remove the corresponding firewall include if installed and validate the remaining persistent firewall configuration. Verify that the table and account lookups now fail. Preserve the research database. Use the regular simulator launch procedure to resume offline work.

### Minimal alternative

Use a disposable local VM with administrator access inside the guest. Start with its virtual NIC disconnected and no host mounts, credentials or Docker socket. Rehearse the identity and firewall with a dummy credential and test IPs inside the guest. A VM avoids modifying the workstation's identity and firewall policies. Use the same two-identity service and deployment acceptance gates inside the VM before connecting a live route.

## Deploy the one-request service

The preceding identity and destination probes are rehearsals. If they used `btp_gateway_guard`, remove that test table before installing the live service. Use an authorized administrator terminal and the trusted reviewed release. The systemd preflight executes as root, so the staged code and Python dependencies must be reviewed, root-owned, and writable only by root. The live unit stays disabled at boot. The CLI runs as the ordinary research account and needs no administrator privileges.

### 1. Stage identities and code

Keep the research account distinct from `btp-gateway`. If you retained the gateway user from the rehearsal, verify its name, nologin shell and primary group rather than recreating it. Create a dedicated socket group and add only the intended research account.

```bash
LAB_USER=bjoni
sudo -v
getent passwd btp-gateway
# Only if the account does not exist:
sudo useradd --system --user-group --no-create-home --shell /usr/sbin/nologin btp-gateway
sudo groupadd --system btp-live-ipc
sudo usermod -aG btp-live-ipc "$LAB_USER"
sudo test ! -e /opt/btp-live
sudo test ! -e /etc/btp-live
sudo install -d -o root -g root -m 0755 /opt/btp-live
sudo install -d -o root -g btp-gateway -m 0750 /etc/btp-live
# From the reviewed project root, with .deps installed from the lockfile:
sudo cp -a services deployment .deps requirements-dev.txt /opt/btp-live/
sudo chown -R root:root /opt/btp-live
sudo chmod -R go-w /opt/btp-live
sudo find /opt/btp-live -type l -print
sudo install -m 0644 deployment/btp-inventory-live.service /etc/systemd/system/
sudo systemd-analyze verify /etc/systemd/system/btp-inventory-live.service
sudo systemctl daemon-reload
```

The symlink scan should be empty. Stop and review a staged symlink before activation. Reopen the research user's login session and confirm `id -nG` includes `btp-live-ipc` and excludes `btp-gateway`. Install and validate the unit without enabling it or starting it.

### 2. Stage exact approval and the one-use grant

Prepare a configured copy of the disabled proposal as documented in [the smoke-test procedure](LIVE_SMOKE_TEST.md). Use a private temporary directory for the grant and deployment JSON. Replace the pinned-address placeholder with the single reviewed public IPv4 address for `openrouter.ai`. Verify the mapping out of band. The application uses the literal address and verifies TLS as `openrouter.ai`; the firewall additionally pins UID, IPv4 address and TCP port.

```bash
# Set PROPOSAL to the absolute path of the operator-approved JSON.
PROPOSAL=/absolute/path/to/approved-inventory.json
PINNED_IPV4=REPLACE_WITH_APPROVED_OPENROUTER_IPV4
PYTHONPATH=.deps:. python3 -m services.inference_gateway.smoke "$PROPOSAL"
WORK=$(mktemp -d)
(
  cd /opt/btp-live
  PYTHONPATH=.deps:. /usr/bin/python3 -c 'from services.inference_gateway.live import release_digest; print(release_digest())'
) > "$WORK/release.sha256"
umask 077
python3 - "$WORK" "$PROPOSAL" "$PINNED_IPV4" "$(id -u "$LAB_USER")" \
  "$(id -u btp-gateway)" "$(getent group btp-live-ipc | cut -d: -f3)" <<'PY_SETUP'
import hashlib
import ipaddress
import json
from pathlib import Path
from secrets import token_urlsafe
import sys

work, proposal = map(Path, sys.argv[1:3])
address = ipaddress.IPv4Address(sys.argv[3])
if not address.is_global or address.is_multicast:
    raise SystemExit("Use the approved global unicast IPv4 address")
token = token_urlsafe(32)
(work / "grant").write_text(token + "\n")
(work / "deployment.json").write_text(json.dumps({
    "api_uid": int(sys.argv[4]), "gateway_uid": int(sys.argv[5]), "socket_gid": int(sys.argv[6]),
    "address": str(address), "grant_sha256": hashlib.sha256(token.encode()).hexdigest(),
    "proposal_sha256": hashlib.sha256(proposal.read_bytes()).hexdigest(),
    "release_sha256": (work / "release.sha256").read_text().strip(),
}, indent=2) + "\n")
PY_SETUP
sudo install -o root -g btp-gateway -m 0640 "$PROPOSAL" /etc/btp-live/proposal.json
sudo install -o root -g btp-gateway -m 0640 "$WORK/deployment.json" /etc/btp-live/deployment.json
sha256sum "$PROPOSAL"
```

Keep the grant file private. Transfer the single-use grant to the approved operator through a protected local channel. Never put it in terminal arguments, shell history, browser state, or research evidence. The administrator verifies the approved model, route, window, workload, account budget and operator identity before staging the two root-owned files. A grant for simulation cannot authorize this service.

### 3. Install the credential and verify access

Use an authorized Bash terminal with a protected local input. A dummy key is appropriate for an offline service startup rehearsal. A genuine key is needed only for the separately approved live window. Refresh sudo before reading the secret.

```bash
sudo -v
IFS= read -r -s -p 'Gateway-only provider credential: ' PROVIDER_KEY
printf '\n'
printf '%s\n' "$PROVIDER_KEY" |
  sudo -n install -o btp-gateway -g btp-gateway -m 0400 /dev/stdin /etc/btp-live/provider-key
unset PROVIDER_KEY
sudo -u btp-gateway test -r /etc/btp-live/provider-key
sudo -u "$LAB_USER" test ! -r /etc/btp-live/provider-key
sudo stat -c '%U %G %a' /etc/btp-live/provider-key
```

Both tests should exit zero and stat should report `btp-gateway btp-gateway 400`. Keep the research directory owner-only. Never make it traversable to the gateway. The gateway has its own state directory at `/var/lib/btp-live`, and the API retains its usual `BTP_DATA`. Keep the key out of the API, worker, target and frontend environments.

### 4. Verify startup, then submit once only after separate approval

```bash
sudo systemctl start btp-inventory-live.service
sudo systemctl is-active btp-inventory-live.service
sudo nft list table inet btp_inventory_live
sudo stat -c '%U %G %a %F' /run/btp-live/ipc/inventory.sock /var/lib/btp-live
sudo -u "$LAB_USER" test ! -r /var/lib/btp-live/accounting.sqlite3
```

Expect an active service, a UID rule permitting only the approved IPv4 address on TCP 443 followed by its reject rule, a `btp-gateway btp-live-ipc 660 socket`, and a gateway-owned `700` state directory. If the service fails, inspect `sudo journalctl -u btp-inventory-live.service -n 30 --no-pager` without printing credentials. Keep the firewall active for the entire run. A normal start applies no provider request. Keep any dummy-key rehearsal disconnected and submit no run during it.

In the approved window, from the research account using its normal `BTP_DATA`:

```bash
PHASH=$(sha256sum "$PROPOSAL" | cut -d' ' -f1)
PYTHONPATH=.deps:. python3 -m services.api.live_inventory run \
  --gateway-uid "$(id -u btp-gateway)" --proposal-sha256 "$PHASH"
```

Enter the single-use grant at the hidden prompt. Success prints `Recorded research run …`. For emergency stop from another research terminal:

```bash
PYTHONPATH=.deps:. python3 -m services.api.live_inventory stop \
  --gateway-uid "$(id -u btp-gateway)"
```

Expect `Gateway stop persisted`. An in-flight transport is cancelled locally and any ambiguous charge remains reserved. A gateway stop, loss of the operator socket, process failure or uncertain response cannot safely be followed by a retry. The ledger admits one attempt for its lifetime.

### 5. Verify accounting and roll back

Stop the unit first. Keep the ledger for reconciliation and keep egress denied until the service is stopped and the key is revoked or removed. The read-only ledger command prints reserved and settled amounts in microdollars. A null charge with a recorded reservation is ambiguous.

```bash
sudo systemctl stop btp-inventory-live.service
sudo -u btp-gateway python3 -c 'import sqlite3; c=sqlite3.connect("file:/var/lib/btp-live/accounting.sqlite3?mode=ro",uri=True); print(c.execute("SELECT reserved,charged,outcome,input_tokens,output_tokens FROM attempt").fetchall())'
sudo rm /etc/btp-live/provider-key
sudo nft delete table inet btp_inventory_live
sudo rm /etc/systemd/system/btp-inventory-live.service
sudo systemctl daemon-reload
```

Use the host's secret-management procedure to revoke the key. If the gateway account is retired, archive its state directory with administrator-only access and handle group membership separately. Do not reset or delete an uncertain ledger. Remove the private grant copy after reconciliation. Keep the release/approval digests and sanitized research evidence.
