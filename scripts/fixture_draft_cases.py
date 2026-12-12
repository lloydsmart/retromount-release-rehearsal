"""Prepare distinct draft-refusal cases inside the fixture publication environment."""
import hashlib
import json
import os
import subprocess
import time
from pathlib import Path
from tempfile import TemporaryDirectory

ASSET_NAMES = {
    "0.0.952": "fixture-unexpected.txt",
    "0.0.953": "SHA256SUMS",
    "0.0.956": "fixture-unexpected.txt",
    "0.0.957": "SHA256SUMS",
}
VERSIONS = set(ASSET_NAMES) | {"0.0.954", "0.0.955"}


def prepare_negative(api, repo, release, directory, version, oid, commit, run_id, body):
    assert repo == "lloydsmart/retromount-release-rehearsal" == os.environ["GITHUB_REPOSITORY"]
    assert run_id == os.environ["GITHUB_RUN_ID"] and os.environ["GITHUB_RUN_ATTEMPT"] == "1"
    assert release["draft"] and release["tag_name"] == "v" + version
    assert release["target_commitish"] == commit and release["body"] == body
    rid = release["id"]
    assert isinstance(rid, int) and rid > 0
    if version in ASSET_NAMES:
        name = ASSET_NAMES[version]
        content = b"Fixture-only unexpected asset\n"
        if name == "SHA256SUMS":
            original = (Path(directory) / name).read_bytes()
            content = (b"1" if original[:1] == b"0" else b"0") + original[1:]
        url = f"https://uploads.github.com/repos/{repo}/releases/{rid}/assets?name={name}"
        # gh obtains the Content-Length required by the upload endpoint from a regular file.
        with TemporaryDirectory() as temp:
            payload = Path(temp) / name
            payload.write_bytes(content)
            row = json.loads(subprocess.check_output(
                ["gh", "api", url, "--method", "POST", "-H", "Content-Type: application/octet-stream",
                 "--input", str(payload)]))
        assert row["name"] == name and row["state"] == "uploaded" and row["size"] == len(content)
        assert row["digest"] == "sha256:" + hashlib.sha256(content).hexdigest()
        print(f"Fixture draft {rid} asset {row['id']} {name} {row['digest']}", flush=True)
    else:
        marker = f"<!-- retromount {oid} {commit} run {run_id} -->"
        assert body.endswith(marker)
        if version == "0.0.954":
            changed = "Fixture directions changed.\n\n" + body
        else:
            assert version == "0.0.955"
            changed = body.removesuffix(marker) + marker.replace(f"run {run_id}", "run 0")
        row = api(f"releases/{rid}", "--method", "PATCH", "-f", "body=" + changed)
        assert row["draft"] and row["body"] == changed
        print(f"Fixture draft {rid} notes SHA-256 {hashlib.sha256(changed.encode()).hexdigest()}", flush=True)


    # Start the publisher's check only after its own read endpoint sees the test input.
    path = f"releases/{rid}"
    for _ in range(20):
        if version in ASSET_NAMES:
            listed = api(path + "/assets", "-H", "Cache-Control: no-cache")
            if [asset["id"] for asset in listed] == [row["id"]]:
                return
        elif api(path, "-H", "Cache-Control: no-cache")["body"] == changed:
            return
        time.sleep(1)
    raise RuntimeError("Fixture draft setup did not become visible")
