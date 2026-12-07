"""授权码文件后缀：作者端默认导出 .txt，客户端 .txt / .lic 都要能导入。

背景：客户用记事本或微信直接打开授权码文件，.lic 后缀在部分环境下会被
系统当成未知类型打不开；改成 .txt 后，老客户手里的 .lic 仍然必须能用。
"""
from __future__ import annotations

import os
import unittest
from unittest import mock

from licensing import rsa_sign, license_core, keygen
from tests.support import LicensingTestCase


class TestAuthorToolExportsTxt(LicensingTestCase):
    def test_gui_save_defaults_to_txt(self):
        """签发器「保存」默认 .txt，且仍允许作者手动选 .lic。"""
        from licensing import keygen_ui

        win = keygen_ui.KeygenWindow.__new__(keygen_ui.KeygenWindow)
        win.output = mock.Mock()
        win.output.get.return_value = "SZL1.token"
        win.status = mock.Mock()
        target = os.path.join(self.tmp.name, "license.txt")

        with mock.patch.object(keygen_ui.filedialog, "asksaveasfilename",
                               return_value=target) as ask:
            win.save_output()

        kwargs = ask.call_args.kwargs
        self.assertEqual(kwargs.get("defaultextension"), ".txt")
        self.assertEqual(kwargs.get("initialfile"), "license.txt")
        patterns = " ".join(str(ft[1]) for ft in kwargs.get("filetypes", []))
        self.assertIn("*.txt", patterns)
        self.assertIn("*.lic", patterns)
        self.assertTrue(os.path.isfile(target))

    def test_gui_save_writes_importable_token(self):
        """导出文件的内容必须能被客户端原样激活（不包额外壳）。"""
        from licensing import keygen_ui

        token = self.issue(order="A001")
        win = keygen_ui.KeygenWindow.__new__(keygen_ui.KeygenWindow)
        win.output = mock.Mock()
        win.output.get.return_value = rsa_sign.split_lines(token)
        win.status = mock.Mock()
        target = os.path.join(self.tmp.name, "license.txt")

        with mock.patch.object(keygen_ui.filedialog, "asksaveasfilename",
                               return_value=target):
            win.save_output()

        with open(target, "r", encoding="utf-8-sig") as fh:
            text = fh.read().lstrip("\ufeff").strip()
        ok, _payload, why = license_core.activate(text)
        self.assertTrue(ok, why)


class TestClientImportsTxtAndLic(LicensingTestCase):
    def _write(self, name: str, token: str) -> str:
        path = os.path.join(self.tmp.name, name)
        with open(path, "w", encoding="utf-8") as fh:
            fh.write(rsa_sign.split_lines(token) + "\n")
        return path

    def test_import_file_accepts_both_suffixes(self):
        """导入文件对话框给出 .txt / .lic，两种文件读出来都能激活。"""
        from licensing import activation_ui

        for index, ext in enumerate((".txt", ".lic"), start=1):
            with self.subTest(ext=ext):
                from licensing import state_store
                state_store.clear_state()
                token = self.issue(order="A00%d" % index)
                path = self._write("license" + ext, token)
                with mock.patch.object(activation_ui.filedialog, "askopenfilename",
                                       return_value=path):
                    text = activation_ui._read_token_file("选择激活文件")
                self.assertTrue(text, "未读到授权文件内容")
                ok, _payload, why = license_core.activate(text)
                self.assertTrue(ok, why)

    def test_import_file_accepts_bom_txt(self):
        """记事本另存的 UTF-8 BOM .txt 也要能导入。"""
        from licensing import activation_ui

        token = self.issue(order="A003")
        path = os.path.join(self.tmp.name, "license-bom.txt")
        with open(path, "w", encoding="utf-8-sig") as fh:
            fh.write(rsa_sign.split_lines(token) + "\n")
        with mock.patch.object(activation_ui.filedialog, "askopenfilename",
                               return_value=path):
            text = activation_ui._read_token_file("选择激活文件")
        ok, _payload, why = license_core.activate(text)
        self.assertTrue(ok, why)

    def test_revocation_scan_accepts_txt(self):
        """revocations 目录里的 .txt 撤销令仍会被自动扫描应用。"""
        self.assertTrue(self.activate(self.issue(order="A001"))[0])
        token, _ = keygen.make_revocation("A001", "用户退款")
        folder = os.path.join(self.tmp.name, "revocations")
        os.makedirs(folder, exist_ok=True)
        self._write(os.path.join("revocations", "revoke.txt"), token)
        self.assertEqual(license_core.scan_revocations(), 1)
        ok, why = license_core.check_license()
        self.assertFalse(ok, why)


if __name__ == "__main__":
    unittest.main()
