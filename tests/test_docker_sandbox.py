import os
import subprocess


def test_docker_launcher_enforces_offline_profile(tmp_path):
    docker = tmp_path / "docker"
    docker.write_text(
        '#!/bin/bash\n'
        'case "$1" in\n'
        'context) echo "${FAKE_ENDPOINT:-unix:///test.sock}" ;;\n'
        'image) echo "${FAKE_VOLUMES:-0}" ;;\n'
        'run) printf "%s\\n" "$@" > "$DOCKER_CALLS"; '
        'head -c "${FAKE_OUTPUT:-0}" /dev/zero >&2; exit "${FAKE_STATUS:-0}" ;;\n'
        'esac\n'
    )
    docker.chmod(0o700)
    calls = tmp_path / "args"
    env = dict(os.environ, PATH=f"{tmp_path}:{os.environ['PATH']}", DOCKER_CALLS=str(calls))
    env.pop("DOCKER_HOST", None)
    command = ["bash", "scripts/run-isolated-target.sh", "sha256:" + "a" * 64]
    subprocess.run(command, env=env, check=True, capture_output=True)
    arguments = calls.read_text().splitlines()
    assert {"--network=none", "--read-only", "--cap-drop=ALL", "--user=65534:65534", "--pull=never",
            "--security-opt=no-new-privileges", "--pids-limit=64"} <= set(arguments)
    assert not any(arg.startswith(("--env", "--volume", "--mount", "--privileged", "--publish"))
                   for arg in arguments)
    calls.unlink()
    for changes in ({"FAKE_VOLUMES": "1"}, {"FAKE_ENDPOINT": "tcp://example.invalid:2375"}):
        result = subprocess.run(command, env={**env, **changes}, capture_output=True)
        assert result.returncode != 0
        assert not calls.exists()


    result = subprocess.run(command, env={**env, "FAKE_OUTPUT": "65536", "FAKE_STATUS": "42"},
                            capture_output=True)
    assert result.returncode == 42
    assert len(result.stdout) == 65536
    result = subprocess.run(command, env={**env, "FAKE_OUTPUT": "65537"}, capture_output=True)
    assert result.returncode != 0
    assert not result.stdout
    assert result.stderr == b"Container observation exceeded 65536 bytes.\n"
