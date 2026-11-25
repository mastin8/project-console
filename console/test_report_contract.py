"""Il report dei progetti nuovi dichiara usage e provenienza Git."""
from __future__ import annotations

import hashlib
import sys
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace

import yaml

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "registers"))

import report_contract  # noqa: E402
import refinements  # noqa: E402
import mandate  # noqa: E402
from workspace import Workspace  # noqa: E402


class ReportContractTests(unittest.TestCase):
    def test_t_report_requires_a_review(self):
        with tempfile.TemporaryDirectory() as tmp:
            workspace = SimpleNamespace(root=Path(tmp))
            self.assertTrue(
                report_contract.review_errors(
                    workspace,
                    {},
                    phase_kind="independent_verification",
                )
            )

    def test_backend_review_checks_proof_hash_and_diff(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "reviews" / "DEMOT" / "attempt-1").mkdir(parents=True)
            proof = root / "reviews" / "DEMOT" / "attempt-1" / "proof.txt"
            proof.write_text("5 test superati\n", encoding="utf-8")
            workspace = SimpleNamespace(root=root)
            review = {
                "review": {
                    "kind": "backend",
                    "title": "Verifica perimetro",
                    "summary": "Un utente vede solo il proprio perimetro.",
                    "route": "/politics/",
                    "steps": ["Apri la pagina e controlla il risultato."],
                    "captured_at": "2099-01-01T10:00:00+01:00",
                    "proof": {
                        "command": "manage.py test",
                        "result": "exit 0",
                        "duration": "1.2 s",
                        "output_path": "reviews/DEMOT/attempt-1/proof.txt",
                        "output_sha256": hashlib.sha256(proof.read_bytes()).hexdigest(),
                    },
                    "diff": {
                        "summary": ["Separato l'accesso tra enti fratelli."],
                        "paths": [],
                    },
                }
            }
            self.assertEqual(
                report_contract.review_errors(
                    workspace,
                    review,
                    phase_kind="independent_verification",
                ),
                [],
            )
            review["review"]["proof"]["output_sha256"] = "0" * 64
            self.assertTrue(
                report_contract.review_errors(
                    workspace,
                    review,
                    phase_kind="independent_verification",
                )
            )

    def test_usage_can_be_measured_or_explicitly_unavailable(self):
        self.assertEqual(
            report_contract.usage_errors(
                {"usage": {"availability": "measured", "input_tokens": 10, "output_tokens": 5}}
            ),
            [],
        )
        self.assertEqual(
            report_contract.usage_errors(
                {"usage": {"availability": "unavailable", "reason": "runtime non espone i token"}}
            ),
            [],
        )
        self.assertTrue(report_contract.usage_errors({}))
        self.assertTrue(
            report_contract.usage_errors(
                {"usage": {"availability": "unavailable"}}
            )
        )

    def test_git_provenance_requires_commits_paths_and_clean_state(self):
        documento = {
            "git": {
                "branch": "feature/prova",
                "worktree": "/tmp/progetto",
                "base_commit": "1234567",
                "head_commit": "89abcde",
                "changed_paths": ["app.py"],
                "dirty_before": [],
                "clean_after": True,
            }
        }
        self.assertEqual(report_contract.git_errors(documento), [])
        self.assertTrue(report_contract.git_errors({}))

    def test_legacy_workspace_skips_new_contract(self):
        workspace = SimpleNamespace(
            require_usage=False,
            require_git_provenance=False,
        )
        self.assertEqual(report_contract.validate(workspace, {}), [])

    def test_prompt_contract_declares_machine_shapes(self):
        workspace = SimpleNamespace(
            require_usage=True,
            require_git_provenance=True,
        )
        righe = report_contract.prompt_contract(workspace)
        testo = "\n".join(righe)
        self.assertIn("USAGE OBBLIGATORIO", testo)
        self.assertIn("GIT OBBLIGATORIO", testo)
        self.assertIn("dirty_before", testo)
        self.assertIn("LISTE YAML", testo)
        self.assertIn("clean_after", testo)

    def test_t_prompt_declares_exact_review_schema_and_workspace_path(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "tasks.yaml").write_text(
                "units:\n"
                "- id: DEMO01\n"
                "  domain: demo\n"
                "  title: Demo\n"
                "tasks:\n"
                "- id: DEMO01T\n"
                "  unit_id: DEMO01\n"
                "  kind: independent_verification\n"
                "  title: Verifica demo\n",
                encoding="utf-8",
            )
            (root / "state.yaml").write_text(
                "schema: project-console-state/1.0\n"
                "active_claims: []\n"
                "tasks:\n"
                "  DEMO01T:\n"
                "    status: pending\n"
                "    attempt: 0\n",
                encoding="utf-8",
            )
            workspace = Workspace.load(root)

            testo = mandate.componi(workspace, "DEMO01T")["text"]

            self.assertIn(f"{root.resolve()}/reviews/DEMO01T/attempt-1", testo)
            self.assertIn("review:", testo)
            self.assertIn("proof:", testo)
            self.assertIn("output_path: reviews/DEMO01T/attempt-1/output.txt", testo)
            self.assertIn("output_sha256:", testo)
            self.assertIn("diff.summary deve essere una LISTA", testo)
            self.assertIn("una chiave generica `files` non soddisfa il contratto", testo)

    def test_delivered_refinement_rejects_report_without_new_contract(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "console.yaml").write_text(
                "require_usage: true\nrequire_git_provenance: true\n",
                encoding="utf-8",
            )
            (root / "reports" / "OBB").mkdir(parents=True)
            (root / "reports" / "OBB" / "attempt-1.yaml").write_text(
                yaml.safe_dump(
                    {
                        "task_id": "OBB",
                        "attempt": 1,
                        "verdict": "pass",
                    },
                    sort_keys=False,
                ),
                encoding="utf-8",
            )
            (root / "refinements.yaml").write_text(
                yaml.safe_dump(
                    {
                        "schema": refinements.SCHEMA,
                        "items": [
                            {
                                "id": "OBB",
                                "phases": {
                                    "E": {
                                        "status": "pending",
                                        "report": "reports/OBB/attempt-1.yaml",
                                    }
                                },
                            }
                        ],
                    },
                    sort_keys=False,
                ),
                encoding="utf-8",
            )
            workspace = Workspace.load(root)
            with self.assertRaisesRegex(ValueError, "report fuori contratto"):
                refinements.update(
                    workspace,
                    "OBB",
                    phase="E",
                    status="delivered",
                    attempt=1,
                    report="reports/OBB/attempt-1.yaml",
                    verdict="pass",
                    test_command="test",
                    test_exit=0,
                    test_duration="1s",
                )


if __name__ == "__main__":
    unittest.main()
