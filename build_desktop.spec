# -*- mode: python ; coding: utf-8 -*-

app = Analysis(["desktop_app.py"])
exe = EXE(PYZ(app.pure), app.scripts, app.binaries, app.datas, [], name="ACC_Coach", console=False)
