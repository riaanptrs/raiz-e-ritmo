import base64, json, os, pathlib, re, subprocess, sys

# No secret values, snippets, or line content may be printed.
RULES = {
    "private-key": re.compile(rb"-----BEGIN (?:RSA |EC |DSA |OPENSSH |ENCRYPTED )?PRIVATE KEY-----"),
    "supabase-secret-key": re.compile(rb"\bsb_secret_[A-Za-z0-9_-]{24,}\b"),
    "github-token": re.compile(rb"\b(?:gh[pousr]_[A-Za-z0-9]{30,}|github_pat_[A-Za-z0-9_]{40,})\b"),
    "openai-api-key": re.compile(rb"\bsk-(?:proj-|svcacct-)[A-Za-z0-9_-]{32,}\b"),
    "aws-access-key-id": re.compile(rb"\b(?:AKIA|ASIA)[A-Z0-9]{16}\b"),
}
JWT = re.compile(rb"\beyJ[A-Za-z0-9_-]{10,}\.([A-Za-z0-9_-]{10,})\.[A-Za-z0-9_-]{16,}\b")

def finding_types(data):
    types = [name for name, pattern in RULES.items() if pattern.search(data)]
    for match in JWT.finditer(data):
        try:
            payload = match.group(1)
            obj = json.loads(base64.urlsafe_b64decode(payload + b"=" * (-len(payload) % 4)))
            if isinstance(obj, dict) and obj.get("role") == "service_role":
                types.append("supabase-legacy-service-role")
                break
        except (ValueError, TypeError):
            pass
    return types

def self_test():
    assert "supabase-secret-key" in finding_types(b"sb_" + b"secret_" + b"a" * 32)
    assert not finding_types(b"sb_" + b"publishable_" + b"a" * 32)
    def jwt(role):
        payload = base64.urlsafe_b64encode(json.dumps({"role": role}).encode()).rstrip(b"=")
        return b"eyJhbGciOiJIUzI1NiJ9." + payload + b"." + b"a" * 32
    assert "supabase-legacy-service-role" in finding_types(jwt("service_role"))
    assert not finding_types(jwt("anon"))

def main():
    self_test()
    files = subprocess.check_output(["git", "ls-files", "-z"]).split(b"\0")
    checked = skipped = failures = 0
    for raw in files:
        if not raw:
            continue
        path = pathlib.Path(os.fsdecode(raw))
        try:
            if path.is_symlink() or not path.is_file() or path.stat().st_size > 2_000_000:
                skipped += 1
                continue
            data = path.read_bytes()
            if b"\0" in data[:8192]:
                skipped += 1
                continue
            checked += 1
            for name in finding_types(data):
                failures += 1
                print(f"Potential {name}; inspect the tracked file privately (path: {str(path)!r}).")
        except OSError:
            failures += 1
            print("A tracked file could not be inspected.")
    print(f"Current tracked tree: {checked} text files inspected, {skipped} non-text/large/symlink files skipped; {failures} potential findings.")
    if failures:
        print("Triage promptly. If a secret is confirmed, revoke/rotate it and review exposure history. Never paste it into a workflow log.")
        return 1
    return 0

if __name__ == "__main__":
    sys.exit(main())
