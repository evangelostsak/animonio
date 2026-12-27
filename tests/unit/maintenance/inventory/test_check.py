import tempfile
import unittest
from pathlib import Path

from animonio.maintenance.inventory.check import (
    KNOWN_HOSTS,
    check,
    check_hosts,
    check_known_hosts,
    check_secrets,
    check_value,
)
from animonio.maintenance.inventory.schema import MARKER, parse_schema

SCHEMA = parse_schema(
    {
        "variables": {
            "ansible_connection": {
                "type": "str",
                "description": "Connection.",
                "required_for": ["local", "ssh"],
                "secret": False,
                "choices": ["local", "ssh"],
            },
            "ansible_host": {
                "type": "str",
                "description": "Address.",
                "required_for": ["ssh"],
                "secret": False,
                "pattern": r"^\w",
            },
            "port": {"type": "int", "description": "Port.", "required_for": [], "secret": False},
            "gpu": {"type": "bool", "description": "GPU.", "required_for": [], "secret": False},
            "token": {"type": "str", "description": "Token.", "required_for": [], "secret": True},
        }
    }
)


class CheckValueTest(unittest.TestCase):
    def test_valid_value_has_no_error(self) -> None:
        self.assertEqual(check_value("h", SCHEMA["ansible_host"], "example.org"), [])

    def test_marker_needs_a_value(self) -> None:
        self.assertEqual(
            check_value("h", SCHEMA["ansible_host"], MARKER),
            ["h: ansible_host still needs a value"],
        )

    def test_wrong_type_is_rejected(self) -> None:
        self.assertEqual(check_value("h", SCHEMA["port"], "22"), ["h: port must be a int"])

    def test_bool_is_not_accepted_as_int(self) -> None:
        self.assertEqual(check_value("h", SCHEMA["port"], value=True), ["h: port must be a int"])

    def test_int_is_accepted_as_int(self) -> None:
        self.assertEqual(check_value("h", SCHEMA["port"], 22), [])

    def test_bool_is_accepted_as_bool(self) -> None:
        self.assertEqual(check_value("h", SCHEMA["gpu"], value=False), [])

    def test_value_outside_choices_is_rejected(self) -> None:
        self.assertEqual(
            check_value("h", SCHEMA["ansible_connection"], "winrm"),
            ["h: ansible_connection must be one of local, ssh"],
        )

    def test_value_not_matching_pattern_is_rejected(self) -> None:
        self.assertEqual(
            check_value("h", SCHEMA["ansible_host"], "-bad"),
            [r"h: ansible_host must match ^\w"],
        )


class CheckHostsTest(unittest.TestCase):
    def test_complete_hosts_pass(self) -> None:
        hostvars = {
            "a": {"ansible_connection": "local"},
            "b": {"ansible_connection": "ssh", "ansible_host": "example.org"},
        }
        self.assertEqual(check_hosts(hostvars, SCHEMA), [])

    def test_undeclared_variable_is_rejected(self) -> None:
        errors = check_hosts({"a": {"ansible_connection": "local", "colour": "red"}}, SCHEMA)
        self.assertEqual(errors, ["a: colour is not declared in the inventory schema"])

    def test_missing_connection_stops_further_requirement_checks(self) -> None:
        self.assertEqual(check_hosts({"a": {}}, SCHEMA), ["a: ansible_connection is required"])

    def test_variable_required_for_the_connection_is_reported(self) -> None:
        errors = check_hosts({"b": {"ansible_connection": "ssh"}}, SCHEMA)
        self.assertEqual(errors, ["b: ansible_host is required for ssh hosts"])

    def test_value_errors_of_later_hosts_are_added_to_earlier_ones(self) -> None:
        hostvars = {
            "a": {"ansible_connection": "local", "port": "x"},
            "b": {"ansible_connection": "local", "port": "y", "gpu": "z"},
        }
        self.assertEqual(
            check_hosts(hostvars, SCHEMA),
            ["a: port must be a int", "b: gpu must be a bool", "b: port must be a int"],
        )

    def test_every_host_is_checked_in_sorted_order(self) -> None:
        errors = check_hosts({"b": {}, "a": {"ansible_connection": "local", "port": "x"}}, SCHEMA)
        self.assertEqual(errors, ["a: port must be a int", "b: ansible_connection is required"])


class CheckSecretsTest(unittest.TestCase):
    def check_files(self, files: dict[str, str]) -> list[str]:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            for name, text in files.items():
                path = root / name
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_text(text, encoding="utf-8")
            return check_secrets(root, SCHEMA)

    def test_plaintext_secret_is_rejected_wherever_it_is_nested(self) -> None:
        errors = self.check_files(
            {
                "hosts.yml": "all:\n  hosts:\n    a:\n      token: plain\n",
                "group_vars/all.yml": "port: 1\n",
            }
        )
        self.assertEqual(errors, ["hosts.yml: token is a secret and must be vault-encrypted"])

    def test_inline_vault_value_is_accepted(self) -> None:
        errors = self.check_files(
            {"host_vars/a/main.yml": "token: !vault |\n  $ANSIBLE_VAULT;1.1\n"}
        )
        self.assertEqual(errors, [])

    def test_encrypted_file_is_skipped(self) -> None:
        errors = self.check_files({"host_vars/a/vault.yml": "$ANSIBLE_VAULT;1.1;AES256\n6162\n"})
        self.assertEqual(errors, [])

    def test_files_after_an_encrypted_file_are_still_checked(self) -> None:
        errors = self.check_files(
            {"a.yml": "$ANSIBLE_VAULT;1.1;AES256\n6162\n", "b.yml": "token: plain\n"}
        )
        self.assertEqual(errors, ["b.yml: token is a secret and must be vault-encrypted"])

    def test_files_are_reported_relative_and_sorted(self) -> None:
        errors = self.check_files({"b.yml": "token: x\n", "a/c.yml": "token: y\n"})
        self.assertEqual(
            errors,
            [
                "a/c.yml: token is a secret and must be vault-encrypted",
                "b.yml: token is a secret and must be vault-encrypted",
            ],
        )


SSH_HOSTS = {"b": {"ansible_connection": "ssh"}}


class CheckKnownHostsTest(unittest.TestCase):
    def test_local_only_inventory_needs_no_pinned_keys(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            self.assertEqual(
                check_known_hosts(Path(directory), {"a": {"ansible_connection": "local"}}), []
            )

    def test_ssh_inventory_without_pinned_keys_is_rejected(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            errors = check_known_hosts(Path(directory), SSH_HOSTS)
            expected = (
                f"{KNOWN_HOSTS}: pin every SSH host key with "
                f"'ssh-keyscan -H <host> >> {Path(directory) / KNOWN_HOSTS}'"
            )
            self.assertEqual(errors, [expected])

    def test_blank_known_hosts_file_is_rejected(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            (Path(directory) / KNOWN_HOSTS).write_text("\n", encoding="utf-8")
            self.assertEqual(len(check_known_hosts(Path(directory), SSH_HOSTS)), 1)

    def test_pinned_keys_are_accepted(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            (Path(directory) / KNOWN_HOSTS).write_text(
                "|1|abc ssh-ed25519 AAAA\n", encoding="utf-8"
            )
            self.assertEqual(check_known_hosts(Path(directory), SSH_HOSTS), [])


class CheckTest(unittest.TestCase):
    def test_inventory_without_hosts_is_rejected(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            listing: dict[str, dict[str, dict[str, object]]] = {"_meta": {"hostvars": {}}}
            self.assertEqual(
                check(Path(directory), SCHEMA, listing), ["the inventory defines no hosts"]
            )

    def test_host_secret_and_key_errors_are_combined_in_order(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            (root / "hosts.yml").write_text("token: plain\n", encoding="utf-8")
            listing = {"_meta": {"hostvars": {"b": {"ansible_connection": "ssh"}}}}
            errors = check(root, SCHEMA, listing)
        self.assertEqual([error.split(":")[0] for error in errors], ["b", "hosts.yml", KNOWN_HOSTS])
