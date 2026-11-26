"""I report hanno un percorso canonico anche quando il workspace e' annidato."""
from __future__ import annotations

import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "registers"))

import mandate  # noqa: E402
import server  # noqa: E402
from workspace import Workspace  # noqa: E402


class DeliveryPathTests(unittest.TestCase):
    def _workspace(self, repository: Path) -> Workspace:
        subprocess.run(
            ["git", "init", "-q", str(repository)],
            check=True,
            capture_output=True,
            text=True,
        )
        root = repository / ".coord"
        (root / "reports").mkdir(parents=True)
        (root / "tasks.yaml").write_text(
            "units:\n"
            "- id: DEMO01\n"
            "  domain: demo\n"
            "  title: Demo\n"
            "tasks:\n"
            "- id: DEMO01E\n"
            "  unit_id: DEMO01\n"
            "  kind: implementation\n"
            "  title: Esecuzione demo\n",
            encoding="utf-8",
        )
        (root / "state.yaml").write_text(
            "schema: project-console-state/1.0\n"
            "active_claims:\n"
            "tasks:\n"
            "  DEMO01E:\n"
            "    status: pending\n"
            "    attempt: 0\n"
            "    kind: implementation\n",
            encoding="utf-8",
        )
        return Workspace.load(root)

    def test_new_mandate_uses_the_absolute_workspace_delivery_path(self):
        with tempfile.TemporaryDirectory() as tmp:
            repository = Path(tmp)
            workspace = self._workspace(repository)

            body = mandate.componi(workspace, "DEMO01E")["text"]
            envelope = mandate.busta(workspace, "DEMO01E")
            expected_report = (
                workspace.reports_dir / "DEMO01E" / "attempt-1.yaml"
            ).resolve()
            expected_pointer = (workspace.reports_dir / "DEMO01E.yaml").resolve()

            self.assertIn(f"CONSEGNA: {expected_report}", body)
            self.assertIn(f"puntatore {expected_pointer}", body)
            self.assertIn(f"report:    {expected_report}", envelope)
            self.assertIn(f"puntatore: {expected_pointer}", envelope)
            self.assertIn("non una `reports/`", envelope)

    def test_legacy_relative_delivery_line_is_rewritten_without_losing_the_body(self):
        with tempfile.TemporaryDirectory() as tmp:
            workspace = self._workspace(Path(tmp))
            body = (
                "FASE: DEMO01E\n\n"
                "CONSEGNA: reports/DEMO01E/attempt-1.yaml "
                "(verifica che NON esista) e il puntatore reports/DEMO01E.yaml.\n\n"
                "Contenuto specifico della fase che deve restare."
            )
            expected_report = (
                workspace.reports_dir / "DEMO01E" / "attempt-1.yaml"
            ).resolve()
            expected_pointer = (workspace.reports_dir / "DEMO01E.yaml").resolve()

            with mock.patch.object(
                mandate.constitution, "prompt_context", return_value=""
            ):
                testo = mandate.con_busta(workspace, "DEMO01E", body)
                gia_canonico = mandate.con_busta(
                    workspace,
                    "DEMO01E",
                    f"CONSEGNA: {expected_report} (verifica che NON esista) "
                    f"e il puntatore {expected_pointer}.",
                )

            self.assertIn(f"CONSEGNA: {expected_report}", testo)
            self.assertIn("Contenuto specifico della fase che deve restare.", testo)
            self.assertNotIn("CONSEGNA: reports/DEMO01E/attempt-1.yaml", testo)
            self.assertIn(f"CONSEGNA: {expected_report}", gia_canonico)
            self.assertNotIn(f"{expected_report}{expected_report}", gia_canonico)

    def test_server_and_mandate_recover_a_report_written_in_the_repository_root(self):
        with tempfile.TemporaryDirectory() as tmp:
            repository = Path(tmp)
            workspace = self._workspace(repository)
            legacy_dir = repository / "reports" / "DEMO01E"
            legacy_dir.mkdir(parents=True)
            (legacy_dir / "attempt-1.yaml").write_text(
                "task_id: DEMO01E\nattempt: 1\nverdict: pass\n",
                encoding="utf-8",
            )
            (repository / "reports" / "DEMO01E.yaml").write_text(
                "task_id: DEMO01E\nattempt: 1\nreport: reports/DEMO01E/attempt-1.yaml\n",
                encoding="utf-8",
            )

            delivery = server.consegna_misurata(workspace, "DEMO01E")

            self.assertEqual(
                workspace.report_roots()[0],
                (workspace.root / "reports").resolve(),
            )
            self.assertEqual(
                workspace.report_roots()[1],
                (repository / "reports").resolve(),
            )
            self.assertTrue(delivery["delivered"])
            self.assertEqual(delivery["attempt"], 1)
            self.assertEqual(delivery["pointer_attempt"], 1)
            self.assertTrue(delivery["legacy_delivery"])
            self.assertEqual(delivery["path"], "../reports/DEMO01E/attempt-1.yaml")
            self.assertEqual(mandate._prossimo_tentativo(workspace, "DEMO01E"), 2)
            self.assertTrue(
                mandate.consegna_gia_scritta(
                    workspace,
                    "DEMO01E",
                    "CONSEGNA: reports/DEMO01E/attempt-1.yaml",
                )
            )


if __name__ == "__main__":
    unittest.main()
