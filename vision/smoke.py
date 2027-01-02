"""Verify the real Live import, setup screen and each renderer without an API call."""
from pathlib import Path
import subprocess
import os
import sys


def launch():
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
    import jarvis
    if os.name == "nt" and os.getenv("GITHUB_ACTIONS") == "true":
        from air_camera import PYTHON
        camera = Path(__file__).with_name("air_camera.py")
        subprocess.run([jarvis.PYTHON, "-I", "-X", "utf8", camera, "--prepare"], check=True, timeout=480)
        subprocess.run([PYTHON, "-I", "-X", "utf8", camera, "--test"], check=True, timeout=120)
        subprocess.run([PYTHON, "-I", "-X", "utf8", camera.with_name("replay_camera.py"), "--build"], check=True, timeout=90)
        subprocess.run([sys.executable, "-m", "unittest", "test_air"], cwd=jarvis.ROOT, check=True)
    subprocess.run([jarvis.PYTHON, "-X", "utf8", __file__, "--inside"],
                   cwd=jarvis.LIVE, check=True, timeout=120)


def check_taskbar_link():
    import windows_icon as icons
    from win32com.client import Dispatch
    from tempfile import TemporaryDirectory
    from unittest.mock import patch
    with TemporaryDirectory() as tmp, patch.object(icons,"pin_folder",return_value=Path(tmp)):
        folder = Path(tmp)
        shell = Dispatch("WScript.Shell")
        assert icons.repair_pin()=="missing"
        pin = folder/"JARVIS.lnk"
        shortcut = shell.CreateShortcut(str(pin))
        shortcut.TargetPath = os.environ["ComSpec"]
        shortcut.WorkingDirectory = str(icons.ROOT)
        shortcut.Arguments = '/d /c "'+str(icons.ROOT/"Start-JARVIS.cmd")+'"'
        shortcut.WindowStyle = 7
        shortcut.Save()
        del shortcut
        before = pin.read_bytes()
        other = folder/"JARVIS (2).lnk"
        foreign = shell.CreateShortcut(str(other))
        foreign.TargetPath = os.environ["ComSpec"]
        foreign.Arguments = "/d /c echo other"
        foreign.Save()
        del foreign
        unrelated = other.read_bytes()
        assert icons.repair_pin()=="updated"
        fixed = shell.CreateShortcut(str(pin))
        assert fixed.TargetPath.lower().endswith("pythonw.exe")
        assert "Start-JARVIS.pyw" in fixed.Arguments and fixed.WindowStyle==1
        assert str(icons.shortcut_icon()).lower() in fixed.IconLocation.lower()
        assert other.read_bytes()==unrelated
        assert icons.repair_pin()=="current"
        assert icons.repair_pin(force=True)=="current"
        backup = Path(os.environ["LOCALAPPDATA"])/"JarvisAbhay"/"shortcut-backups"
        assert any(p.read_bytes()==before for p in backup.glob("*.lnk.bak"))
        print("Taskbar migration, backup and unrelated link verified",flush=True)


def check():
    import runpy
    sys.path.insert(0, str(Path.cwd()))
    import main

    def exercise():
        ui = main.JarvisUI("face.png")
        stage = ui.vision
        win = ui._win
        ui._app.processEvents()
        if win._ready or not win._overlay or not win._overlay.isVisible():
            raise RuntimeError("Expected a clean profile with the first-run setup visible")
        if os.name=="nt" and os.getenv("GITHUB_ACTIONS")=="true":
            import windows_icon
            assert windows_icon.install() is None
            assert windows_icon.install(force=True)
            assert windows_icon.install() is None
            assert windows_icon.shortcut_icon().read_bytes()==windows_icon.ICON.read_bytes()
            assert not stage.settings_popup.logo.pixmap().isNull()
            print("Waveform icon and shortcut refresh verified",flush=True)
            check_taskbar_link()
            assert not win.windowIcon().pixmap(32,32).isNull()
            print("JARVIS icon and shortcut identity verified")
            import wake_bridge
            assert main.WakeWordDetector is wake_bridge.Detector
            assert main.wake_is_ready()
            detector=main.WakeWordDetector(lambda:None)
            assert detector.start()
            detector.stop()
            assert main.JarvisLive._open_session.__module__=="live_fallback"
            assert main.JarvisLive._on_wake_detected.__module__=="live_fallback"
            from stt.offline import OfflineSpeech
            assert OfflineSpeech().load().name=="TinyASR"
            stage.settings_popup.refresh()
            stage.settings_popup.diagnostics.click()
            ui._app.processEvents()
            assert stage.health_panel.isVisible()
            assert stage.health_panel.update_status.text().startswith("GitHub")
            assert stage.health_panel.results["Hey Jarvis"][0] == "Ready"
            assert stage.health_panel.results["hand tracking"][0] == "Ready"
            assert stage.health_panel.bar.value() == len(stage.health_panel.cells)
            stage.health_panel.close()
            assert stage.settings_popup.wake.text().startswith("Hey Jarvis")
        if not stage.phone:
            raise RuntimeError("Phone integration did not initialise")
        from unittest.mock import patch
        stage.link_controls()
        ui._app.processEvents()
        assert stage.sharing.isVisible() and not stage.phone.exchange.grants
        from PyQt6.QtGui import QImage
        from PyQt6.QtMultimedia import QCamera, QVideoSink
        from PyQt6.QtCore import Qt
        with patch.object(stage.phone,"locked",return_value=False),patch.object(stage.phone,"credential","testing"):
            panel=stage.sharing
            assert panel.duration.count()==4 and panel.duration.currentIndex()==0
            panel.finish_vpn("login","Sign in to Tailscale")
            panel.tick()
            assert "Sign in to Tailscale" in panel.status.text()
            panel.duration.setCurrentIndex(1)
            from PyQt6.QtWidgets import QMessageBox
            with patch.object(QMessageBox,"question",return_value=QMessageBox.StandardButton.No):
                panel.boxes["webcam"].setChecked(True)
            assert not panel.boxes["webcam"].isChecked() and panel.cam is None
            panel.boxes["camera"].setChecked(True)
            image=QImage(90,70,QImage.Format.Format_RGB32)
            image.fill(Qt.GlobalColor.cyan)
            panel.publish("camera",image)
            panel.tick()
            assert panel.preview.pixmap() and not panel.preview.pixmap().isNull()
            panel.close()
            assert not stage.phone.exchange.frames and not stage.phone.exchange.active("camera")
        stage.sharing.close()
        print("Link controls start with sharing disabled",flush=True)
        from PyQt6.QtTest import QTest
        def check_screen():
            ui._app.processEvents()
            assert win.centralWidget() is stage and stage.isVisible()
            assert win.engine_widgets.isHidden()
            assert not win._left_panel.isVisible() and not win._right_panel.isVisible()
        def snapshot(name):
            if os.getenv("JARVIS_UI_TEST_IMAGES"):
                win.grab().save(str(Path(os.environ["JARVIS_UI_TEST_IMAGES"])/(name+".png")))
        def complete_setup():
            with patch("memory.config_manager.update_config"), patch("core.gemini.api_key"):
                win._overlay.key.setText("test-only")
                win._overlay.submit()
            assert win._ready and win._overlay is None
            check_screen()
        check_screen()
        snapshot("Setup")
        complete_setup()
        if sys.platform == "win32":
            assert not stage.air.isHidden() and stage.air.proc is None
            stage.air.active = stage.air.practice = True
            stage.air.perform("screenshot")
            assert stage.note == "Practice · screenshot"
            stage.air.stop()
            with patch("air_button.QProcess") as spawn:
                import base64
                from PyQt6.QtCore import QBuffer, QIODevice
                from PyQt6.QtGui import QImage
                stage.air.click()
                assert stage.air.busy and stage.air.isEnabled()
                view=stage.air.preview
                assert view.isVisible() and not view.grab().isNull()
                stage.air.click()
                assert view.isHidden()
                spawn.reset_mock()
                stage.log("You: Jarvis, practice hand mouse.")
                spawn.assert_called_once()
                assert stage.air.automatic and stage.air.mouse and stage.air.practice
                worker=spawn.return_value
                img=QImage(128,96,QImage.Format.Format_RGB32)
                img.fill(0xff345678)
                buf=QBuffer()
                buf.open(QIODevice.OpenModeFlag.WriteOnly)
                assert img.save(buf,"JPEG")
                packet=b"AIR FRAME 1 "+base64.b64encode(bytes(buf.data()))
                worker.readAllStandardOutput.side_effect=[b"AIR READY\r\n"+packet[:10],
                    packet[10:]+b"\r\nAIR MOVE 0.2 0.3\nAIR DOWN\n"]
                stage.air.read(worker)
                assert view.image.isNull() and not stage.air.active and stage.air.busy
                assert stage.air.tracker_ready
                stage.air.read(worker)
                assert stage.note=="Practice · DOWN" and stage.air.pointer is None
                assert view.image.width()==128 and view.action=="Pinch held"
                assert view.x()==18 and view.y()+view.height()==stage.height()-18
                assert not view.grab().isNull()
                assert not view.frame("FRAME 1 ?","Auto")
                stage.log("You: Jarvis, stop hand mouse.")
                assert view.isHidden() and view.image.isNull()
                assert stage.air.proc is None and not stage.air.active
                stage.log("You: Jarvis, start hand gestures.")
                assert stage.air.automatic and stage.air.pointer is not None
                stage.air.stop()
            if os.getenv("GITHUB_ACTIONS")=="true":
                # Physical capture is the only substituted input. Spy on OS calls
                # so the click exercises the normal live path without moving the runner's mouse.
                import win32api
                replay=str(Path(__file__).with_name("replay_camera.py"))
                with patch("air_button.WORKER",replay), patch.object(win32api,"SetCursorPos") as move, \
                        patch.object(win32api,"mouse_event"), patch("air_button.shortcut",return_value=True) as keys:
                    point=stage.air.geometry().center()
                    assert stage.childAt(point) is stage.air
                    QTest.mouseClick(stage.air,Qt.MouseButton.LeftButton)
                    seen=set()
                    for _ in range(400):
                        QTest.qWait(50)
                        seen.add((view.mode,view.status,view.action))
                        if move.called and keys.called:break
                        if stage.air.proc is None:break
                    print("Camera replay:",stage.note,sorted(seen),move.call_count,
                          [call.args[0] for call in keys.call_args_list],flush=True)
                    assert stage.air.active and stage.air.automatic and view.isVisible()
                    assert view.image.width()==256 and any(m=="Auto" and s=="Hand tracked" for m,s,_ in seen)
                    assert move.called and keys.called and keys.call_args.args[0]=="back"
                    QTest.mouseClick(stage.air,Qt.MouseButton.LeftButton)
                    assert stage.air.proc is None and view.isHidden() and view.image.isNull()
                    assert stage.air.pointer is None and not stage.air.guard.isActive()
                from camera_check import Check
                check=Check()
                check.show()
                with patch("air_button.WORKER",replay):
                    check.toggle()
                for _ in range(150):
                    QTest.qWait(100)
                    if check.air.active and check.air.preview.recognized:break
                check.refresh()
                assert "Video: Connected" in check.state.text() and check.air.pointer is None
                assert check.air.preview.tracked and check.air.preview.recognized
                print("Camera diagnostic:",check.state.text(),flush=True)
                check.close()
                assert check.air.proc is None
        for mode in ["wave", "face", "orb", "wave"]:
            stage.choose(mode)
            ui._app.processEvents()
            if stage.grab().isNull() or stage.mode != mode:
                raise RuntimeError(f"Could not render {mode}")
            snapshot(mode)
        stage.choose("face")
        ui.show_content("NEWS", "Startup briefing")
        QTest.qWait(1600)
        check_screen()
        assert stage.results.isVisible() and not win._content_panel.isVisible()
        stage.results.click()
        assert win._content_panel.isVisible()
        stage.dismiss_result.click()
        check_screen()
        assert stage.mode=="face"
        ui.prompt_reconfig()
        check_screen()
        assert win._overlay.isVisible()
        complete_setup()
        snapshot("Reconnected")
        win._cam_stream_sig.emit(True)
        assert stage.media.isVisible()
        win._cam_stream_sig.emit(False)
        assert stage.media.isHidden()
        check_screen()
        win.activateWindow()
        QTest.qWait(150)
        QTest.keyClick(win,Qt.Key.Key_F8)
        ui._app.processEvents()
        assert stage.settings_popup.isVisible()
        snapshot("Settings")
        if os.name=="nt":
            import github_update
            sheet = stage.settings_popup
            assert sheet.version_label.text().startswith("Current version")
            with patch.object(github_update,"installed",return_value={"sha":"a"*40}):
                for answer,expected in [({"object":{"sha":"a"*40}},"Up to date"),(TimeoutError(),"Cannot reach")]:
                    with patch.object(github_update,"api",side_effect=[answer]):
                        sheet.check_button.click()
                        assert not sheet.check_button.isEnabled()
                        for _ in range(100):
                            QTest.qWait(20)
                            if sheet.check_button.isEnabled():
                                break
                        assert sheet.check_button.isEnabled()
                        assert sheet.update_message.text().startswith(expected), sheet.update_message.text()
                        assert sheet.isVisible()
            print("Settings version and manual update button verified",flush=True)
            import update_popup
            with patch.object(github_update,"receipt",return_value=("aaaa → bbbb","Added   vision/example.py")):
                update_popup.show_receipt(stage)
                popup = stage.update_receipt
                QTest.qWait(50)
                assert popup.isVisible() and "bbbb" in popup.summary.text()
                assert "example.py" in popup.details.toPlainText()
                popup.dismiss.click()
            from PyQt6.QtCore import QTimer
            for choice in ("repair","dismiss"):
                def choose():
                    active = ui._app.activeModalWidget()
                    if isinstance(active,update_popup.UpdatePopup):
                        getattr(active,choice).click()
                QTimer.singleShot(100,choose)
                answer = update_popup.ask("Update interrupted","Retry once?","Try repair")
                assert answer == (choice=="repair")
            print("Update receipt and repair choices verified",flush=True)
        stage.settings_popup.tints["Ocean"].click()
        stage.settings_popup.slider.setValue(113)
        assert stage.tint=="Ocean" and stage.opacity==142
        stage.settings_popup.options["wave"].click()
        assert stage.mode=="wave"
        stage.settings_popup.options["face"].click()
        stage.settings_popup.close()
        with patch.object(win,"on_remote_clicked",return_value=("http://localhost","test-only")):
            for action,field in [("customize","customize"),("audio_devices","audio"),
                                 ("memory_panel","memory"),("providers","providers"),
                                 ("plugin_settings","plugin_settings"),("plugin_manager","plugin_manager"),
                                 ("remote","remote")]:
                getattr(win,"_open_"+action)()
                ui._app.processEvents()
                page = getattr(win,"_"+field+"_overlay")
                assert page and page.isVisible(), action
                assert page.property("visionTint") == "Ocean", action
                assert not page.grab().isNull()
                print("Glass panel verified",action,flush=True)
                page.hide()
        win.resize(1024,710)
        QTest.qWait(500)
        check_screen()
        assert stage.mode=="face"
        ui.show_confirm("Test action","Test only")
        check_screen()
        assert win._confirm_overlay.isVisible()
        ui.hide_confirm()
        with patch.object(type(win),"_check_config",return_value=True):
            reopened=type(win)("face.png")
        assert reopened.stage.tint=="Ocean" and reopened.stage.opacity==142
        reopened._widget_first=True
        reopened.show()
        QTest.qWait(350)
        assert reopened.isHidden() and reopened.compact.isVisible()
        assert reopened.compact.windowFlags() & Qt.WindowType.WindowStaysOnTopHint
        reopened.compact.restore(False)
        QTest.qWait(2200)
        assert reopened._overlay is None and reopened.stage.mode=="face"
        assert reopened.stage.isVisible() and reopened.engine_widgets.isHidden()
        reopened._content_sig.emit("BACKGROUND TASK","Finished")
        QTest.qWait(400)
        assert reopened.stage.isVisible() and reopened.engine_widgets.isHidden()
        reopened.stage.open_result()
        ui._app.processEvents()
        assert reopened._content_panel.property("visionTint")=="Ocean"
        assert not reopened._content_panel.grab().isNull()
        reopened.stage.close_result()
        reopened.stage.log("You: Jarvis, open personal.")
        center=reopened.stage.personal
        assert center.isVisible()
        assert center.continuous.text().startswith("Continuous")
        assert "OmniRoute" in [center.engine.itemText(i) for i in range(center.engine.count())]
        import ultron_tools
        assert "Task counts" in ultron_tools.report(center.jobs,center.name())
        reopened.stage.voice_identity()
        ui._app.processEvents()
        identity=reopened.stage.identity_dialog
        assert identity.isVisible() and identity.property("visionTint")=="Ocean"
        assert identity.state.text() and not identity.grab().isNull()
        identity.close()
        print("Voice ID and continuous Pilot UI verified",flush=True)
        reopened.stage.local_tool({"action":"learn_n8n"})
        for _ in range(100):
            QTest.qWait(10)
            if not center.busy:break
        assert "Manual Trigger" in center.output.toPlainText()
        center.tabs.setCurrentIndex(0)
        center.editor.setPlainText("Personal queue smoke")
        center.enqueue()
        assert center.selected()['state']=='Queued'
        center.cancel_job()
        center.hide()
        reopened.stage.log("You: Jarvis, open pilot.")
        projects=reopened.stage.projects
        assert projects.isVisible() and projects.operation.currentText()=="Pilot routine"
        projects.editor.setPlainText("Check local handoff")
        projects.add("Task")
        with patch("project_hub.request",side_effect=AssertionError("Unexpected service call")):
            projects.review()
            for _ in range(200):
                QTest.qWait(10)
                if not projects.busy:break
            assert "Planner" in projects.output.toPlainText()
        reopened.close()
        QTest.qWait(120)
        assert not projects.isVisible()
        compact = reopened.compact
        assert compact.isVisible() and reopened.isHidden()
        assert compact.windowFlags() & Qt.WindowType.WindowStaysOnTopHint
        assert compact.screen().availableGeometry().contains(compact.geometry())
        if os.name == "nt":
            import ctypes
            assert ctypes.windll.user32.GetWindowLongW(int(compact.winId()), -20) & 8
            reopened.stage.settings_popup.above.setChecked(False)
            compact.present()
            assert not compact.windowFlags() & Qt.WindowType.WindowStaysOnTopHint
            reopened.stage.settings_popup.above.setChecked(True)
            compact.present()
        compact.expand.click()
        QTest.qWait(200)
        assert reopened.isVisible() and reopened.isMaximized()
        assert compact.isHidden() and reopened.stage.mode == "face"
        reopened.close()
        QTest.qWait(180)
        assert reopened.compact is compact and compact.isVisible() and compact.timer.isActive()
        reopened._log_sig.emit("You: Jarvis, open the main window.")
        QTest.qWait(150)
        assert reopened.isVisible() and compact.isHidden()
        reopened.hide()
        stage.choose("wave")
        print("JARVIS workspace, setup, camera, settings, briefing, reconfiguration and confirmation OK",flush=True)
        win.hide()
    main.main = exercise
    runpy.run_path(str(Path(__file__).with_name("run.py")), run_name="__main__")


if __name__ == "__main__":
    if sys.argv[1:] == ["--inside"]:
        check()
    else:
        launch()
