from qtsymbols import *
import time, gobject, NativeUtils, windows
from myutils.config import globalconfig, ui_settings
from myutils.utils import str2rgba
from myutils.wrapper import threader
from gui.buttonbar import IconLabelX, ButtonBar
from gui.qevent import TransparentChangedEvent
from gui.usefulwidget import resizableframeless, qwidget_screen


def _left_right_radius(r, merge, is_left=False):
    if merge:
        if is_left:
            return """
            border-top-left-radius: %spx;
            border-bottom-left-radius: %spx;
            border-top-right-radius: 0;
            border-bottom-right-radius: 0;
            """ % (r, r)
        else:
            return """
            border-top-right-radius: %spx;
            border-bottom-right-radius: %spx;
            border-top-left-radius: 0;
            border-bottom-left-radius: 0;
            """ % (r, r)
    else:
        return "border-radius:%spx" % r


def install_left_toolbar_patch(ui_globals: dict):
    cls = ui_globals.get("TranslatorWindow")
    if cls is None:
        raise RuntimeError("未在 translatorUI.py 中找到 TranslatorWindow 类")

    orig_addbuttons = cls.addbuttons
    orig_create_buttons = cls.create_buttons

    @threader
    def simulate_alt_shift_s(self):
        # 如果 Alt+Shift+S 是发给绑定游戏的（而不是系统/其他软件的全局热键），取消下面 3 行注释：
        # if gobject.base.hwnd:
        #     windows.SetForegroundWindow(gobject.base.hwnd)
        #     time.sleep(0.05)
        windows.keybd_event(0x12, 0, 0, 0)  # Alt 按下
        windows.keybd_event(0x10, 0, 0, 0)  # Shift 按下
        windows.keybd_event(0x53, 0, 0, 0)  # S 按下
        time.sleep(0.05)
        windows.keybd_event(0x53, 0, windows.KEYEVENTF_KEYUP, 0)  # S 松开
        windows.keybd_event(0x10, 0, windows.KEYEVENTF_KEYUP, 0)  # Shift 松开
        windows.keybd_event(0x12, 0, windows.KEYEVENTF_KEYUP, 0)  # Alt 松开

    def patched_create_buttons(self):
        btns = globalconfig["toolbutton"]["buttons"]
        if "alt_shift_s" not in btns:
            btns["alt_shift_s"] = {
                "use": True,
                "tip": "截图 (Alt+Shift+S)",
                "icon": "fa.camera",
                "align": 0,
            }
        rank2 = globalconfig["toolbutton"]["rank2"]
        if "alt_shift_s" not in rank2:
            rank2.append("alt_shift_s")

        results = orig_create_buttons(self)
        tip = btns["alt_shift_s"].get("tip", "Alt+Shift+S")
        results.append(
            (self.simulate_alt_shift_s, None, tip, "alt_shift_s", None, None, None)
        )
        return results

    def patched_adjustminwidth(self):
        p: QWidget = self.parent()
        if self.v:
            w = self.cntbtn * IconLabelX.h()
            if globalconfig.get("verticalhorizontal", False):
                p.setMinimumHeight(max(int(w), 200))
                p.setMinimumWidth(
                    self.width() + ui_settings.get("min_auto_height", 0)
                )
            else:
                p.setMinimumHeight(max(int(w), ui_settings.get("min_auto_height", 0)))
                p.setMinimumWidth(max(self.width() + 100, 200))
        else:
            w = self.cntbtn * IconLabelX.w()
            p.setMinimumWidth(max(int(w), 200))
            p.setMinimumHeight(self.height() + ui_settings.get("min_auto_height", 0))

    ButtonBar.adjustminwidth = patched_adjustminwidth

    def patched_addbuttons(self):
        self.titlebar.buttonalight = lambda name: 0
        self.titlebar.setbuttonsize(True)
        return orig_addbuttons(self)

    def patched_setbuttonsizeX(self):
        self.changeextendstated()
        self.titlebar.move(0, 0)

    def patched_verticalhorizontal(self, v):
        self.changeextendstated()
        self.titlebar.setDirection(True)
        self.translate_text.verticalhorizontal(v)
        self.titlebar.move(0, 0)
        self.titlebar.setFixedHeight(self.height())
        self.titlebar.setFixedWidth(int(IconLabelX.w()))
        self.titlebar.adjustminwidth()
        self.enterfunction()

    def patched_refreshtoolicon(self):
        self.titlebar.setbuttonsize(True)
        self.titlebar.adjustminwidth()
        self.titlebar.refreshtoolicon()
        self.set_color_transparency()
        self.seteffect()

    def patched_dynamicextraheight(self):
        if self.radiu_valid:
            return int(IconLabelX.w())
        if (not globalconfig.get("hidetools", False)) and globalconfig.get(
            "locktools", False
        ):
            return int(IconLabelX.w())
        return 0

    def patched_changeextendstated(self):
        dw = self.dynamicextraheight()
        self.translate_text.move(dw, 0)
        width = max(1, int(self.width() - dw))
        self.translate_text.resize(width, self.height())

    def patched_resizeEvent(self, e: QResizeEvent):
        resizableframeless.resizeEvent(self, e)
        wh = self.dynamicextraheight()
        width = max(1, int(self.width() - wh))
        self.translate_text.resize(width, self.height())
        self.translate_text.move(wh, 0)
        if e.oldSize().height() != e.size().height():
            self.titlebar.setFixedHeight(self.height())
        self.titlebar.move(0, 0)

    def patched_textAreaChanged(self, size: QSize):
        if self.translate_text.cleared:
            return
        if not globalconfig.get("adaptive_height", True):
            self.translate_text.scrolltoend()
            return
        if globalconfig.get("verticalhorizontal", False):
            limit = min(size.width(), qwidget_screen(self).geometry().width())
            newW = limit + self.dynamicextraheight()
            size = QSize(newW, self.height())
            self.smooth_resizer.stop()
            self.smooth_resizer2.stop()
            self.smooth_resizer4.stop()
            if self.isdoingsomething():
                self.resizeFuck(size)
                return
            if globalconfig.get("top_align", 0) == 0:
                self.smooth_resizing3(size)
            else:
                if newW > self.width():
                    self.resizeFuck(size)
                else:
                    self.smooth_resizer4.setStartValue(self.width())
                    self.smooth_resizer4.setEndValue(newW)
                    self.smooth_resizer4.start()
        else:
            limit = min(size.height(), qwidget_screen(self).geometry().height())
            newHeight = limit
            size = QSize(self.width(), newHeight)
            self.smooth_resizer.stop()
            self.smooth_resizer2.stop()
            if self.isdoingsomething():
                self.resizeFuck(size)
                return
            if globalconfig.get("top_align", 0) == 0:
                if newHeight > self.height():
                    self.resizeFuck(size)
                else:
                    self.smooth_resizer.setStartValue(self.height())
                    self.smooth_resizer.setEndValue(newHeight)
                    self.smooth_resizer.start()
            else:
                if newHeight > self.height():
                    self.smooth_resizing2(size)
                else:
                    self.smooth_resizer2.setStartValue(self.size())
                    self.smooth_resizer2.setEndValue(size)
                    self.smooth_resizer2.start()

    def patched_set_color_transparency(self):
        radiu_valid = self.radiu_valid
        NativeUtils.SetCornerNotRound(
            self.winid, False, ui_settings.get("yuanjiao_sys", False)
        )
        self.changeextendstated()
        use_r1 = radiu_valid * min(
            self.translate_text.height() // 2,
            self.translate_text.width() // 2,
            ui_settings.get("yuanjiao_r", 0),
        )
        use_r2 = radiu_valid * min(
            self.titlebar.height() // 2,
            self.titlebar.width() // 2,
            ui_settings.get("yuanjiao_r", 0),
        )
        text_r = _left_right_radius(
            use_r1,
            (radiu_valid or globalconfig.get("locktools", False))
            and self.titlebar.isVisible(),
            is_left=False,
        )
        bar_r_single = _left_right_radius(use_r2, False)
        bar_r_merged = _left_right_radius(radiu_valid * use_r2, True, is_left=True)

        transparent_value_actually = max(
            (1 - ui_settings.get("transparent_EX", False)) * 100 / 255,
            ui_settings.get("transparent", 10)
            * (not ui_settings.get("backtransparent", False)),
        )
        self.translate_text.setStyleSheet(
            "Textbrowser{border-width: 0;%s;background-color: %s}"
            % (
                text_r,
                str2rgba(
                    ui_settings.get("backcolor", "#ffaaff"),
                    transparent_value_actually,
                ),
            )
        )
        self.titlebar.setstyle(bar_r_merged, bar_r_single)
        QApplication.postEvent(
            self.translate_text.textbrowser,
            TransparentChangedEvent(transparent_value_actually),
        )

    @property
    def patched_mousetranscheckrect(self):
        if (
            globalconfig.get("locktoolsEx", False)
            and (not self.titlebar.isVisible())
            and (not gobject.base.settin_ui.isVisible())
        ):
            return QRect()
        btn: QWidget = self.titlebar.buttons["mousetransbutton"]
        usegeo = btn.geometry()
        usegeo = QRect(
            usegeo.x(),
            usegeo.y() - usegeo.height(),
            usegeo.width(),
            usegeo.height() * 3,
        )
        return usegeo.intersected(self.rect())

    @property
    def patched_locktoolsExcheckrect(self):
        btn: QWidget = self.titlebar.buttons["locktoolsbutton"]
        usegeo = btn.geometry()
        usegeo = QRect(
            usegeo.x(),
            usegeo.y() - usegeo.height(),
            usegeo.width(),
            usegeo.height() * 3,
        )
        return usegeo.intersected(self.rect())

    cls.simulate_alt_shift_s = simulate_alt_shift_s
    cls.create_buttons = patched_create_buttons
    cls.addbuttons = patched_addbuttons
    cls.setbuttonsizeX = patched_setbuttonsizeX
    cls.verticalhorizontal = patched_verticalhorizontal
    cls.refreshtoolicon = patched_refreshtoolicon
    cls.dynamicextraheight = patched_dynamicextraheight
    cls.changeextendstated = patched_changeextendstated
    cls.resizeEvent = patched_resizeEvent
    cls.textAreaChanged = patched_textAreaChanged
    cls.set_color_transparency = patched_set_color_transparency
    cls.mousetranscheckrect = patched_mousetranscheckrect
    cls.locktoolsExcheckrect = patched_locktoolsExcheckrect
