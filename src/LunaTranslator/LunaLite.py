import time, uuid, json, os, threading, functools, importlib
from collections import OrderedDict
from itertools import islice
from ctypes import cast, c_wchar_p
from ctypes.wintypes import UINT, WPARAM, LPARAM
from traceback import print_exc
from urllib.parse import unquote

import qtawesome
import gobject
import windows
import NativeUtils
import gui.fluent
from qtsymbols import *
from NativeUtils import getcurrexe
from gobject import sys_le_xp
from language import Languages
from myutils.config import (
    globalconfig,
    ui_settings,
    savehook_new_list,
    findgameuidofpath,
    magpie_config,
    static_data,
    getlanguse,
    _TR,
    saveallconfig,
    dynamiclink,
    relpath,
)
from myutils.keycode import mod_map_r
from myutils.utils import (
    find_or_create_uid,
    parsekeystringtomodvkcode,
    checkpostusing,
    stringfyerror,
    targetmod,
    nowisdark,
)
from myutils.wrapper import threader, tryprint
from myutils.hwnd import getExeIcon
from myutils.post import POSTSOLVE
from myutils.somedatabase import somedatabase
from textio.textsource.texthook import texthook
from gui.selecthook import hookselect
from gui.translatorUI import TranslatorWindow
from gui.attachprocessdialog import AttachProcessDialog
from gui.gamemanager.common import startgame
from gui.dynalang import LAction, LDialog
from gui.usefulwidget import (
    PopupWidget,
    pixmapviewer,
    create_centered_rect,
    closeashidewindow,
    makesubtab_lazy,
    makegrid,
    makescrollgrid,
    getIconButton,
    D_getsimplecombobox,
    D_getspinbox,
    D_getdoclink,
)
from gui.RichMessageBox import RichMessageBox
from gui.rendertext.texttype import TextType
from gui.qevent import DarkLightChangedEvent
from gui.fluent.frameless import FluentFramelessWindowMixin
from gui.fluent.titlebar import FluentTitleBar
from gui.fluent.tabwidget import FluentTabWidget
from gui.setting.display import display_nav_children
from gui.setting.transopti import transopti_nav_children
from gui.setting.hotkey import setTab_quick, registrhotkeys
from gui.setting.about import setTab_about


class _NoOp:
    """屏蔽未加载模块（翻译/查词/TTS/历史/Web）的空桩，防止悬浮窗或快捷键偶发调用报错"""
    def __getattr__(self, _):
        return self

    def __call__(self, *a, **kw):
        return self

    def emit(self, *a, **kw):
        pass


# ==================== 精简版设置页（跳过 translate / cishu / tts / ocr） ====================

def _hook_btn_game():
    btn = getIconButton(
        gobject.base.createattachprocess,
        icon=globalconfig["toolbutton"]["buttons"]["selectgame"]["icon"],
        enable=True,
        fix=False,
    )
    btn.setText("选择游戏")
    btn.setStyleSheet("")
    btn.setFixedHeight(32)
    return btn


def _hook_btn_text():
    btn = getIconButton(
        lambda: gobject.base.hookselectdialog.showsignal.emit(),
        icon=globalconfig["toolbutton"]["buttons"]["selecttext"]["icon"],
        enable=True,
        fix=False,
    )
    btn.setText("选择文本")
    btn.setStyleSheet("")
    btn.setFixedHeight(32)
    return btn


def _hook_btn_gamemanager():
    btn = getIconButton(
        lambda: gobject.base.translation_ui.showsavegame_signal.emit(),
        icon=globalconfig["toolbutton"]["buttons"]["gamepad_new"]["icon"],
        fix=False,
    )
    btn.setText("游戏管理")
    btn.setStyleSheet("")
    btn.setFixedHeight(32)
    return btn


def _hook_grid():
    dic = globalconfig
    return [
        [D_getdoclink("hooksettings.html")],
        [
            "代码页",
            (
                D_getsimplecombobox(
                    ["自动"] + static_data["codepage_display"],
                    dic,
                    "codepage_value",
                    lambda x: gobject.base.textsource.setsettings(),
                    internal=[0] + static_data["codepage_real"],
                    default=0,
                    sizeX=True,
                ),
                2,
            ),
            "",
            "",
        ],
        [
            "刷新延迟_(ms)",
            (
                D_getspinbox(
                    0, 10000, dic, "textthreaddelay",
                    callback=lambda x: gobject.base.textsource.setsettings(),
                    default=500,
                ),
                2,
            ),
        ],
        [
            "最大缓冲区长度",
            (
                D_getspinbox(
                    0, 1000000, dic, "maxBufferSize",
                    callback=lambda x: gobject.base.textsource.setsettings(),
                    default=3000,
                ),
                2,
            ),
        ],
        [
            "最大缓存文本长度",
            (
                D_getspinbox(
                    0, 1000000000, dic, "maxHistorySize",
                    callback=lambda x: gobject.base.textsource.setsettings(),
                    default=1000000,
                ),
                2,
            ),
        ],
        [
            "最大允许输出文本长度",
            (
                D_getspinbox(0, 1000000000, dic, "maxOutputSize", default=10000),
                2,
            ),
        ],
    ]


def _setTabOne_lite(self, basel: QVBoxLayout):
    btn_wid, do = makegrid(
        [[_hook_btn_game, "", _hook_btn_text, "", _hook_btn_gamemanager, ""]],
        delay=True,
        topmargin=16,
    )
    basel.addWidget(btn_wid)
    do()
    hook_lay = QVBoxLayout()
    basel.addLayout(hook_lay, 1)
    makescrollgrid(_hook_grid(), hook_lay)


class SettingLite(FluentFramelessWindowMixin, closeashidewindow):
    def __init__(self, parent):
        super().__init__(
            parent,
            posinit=globalconfig.get(
                "setting_geo_2", create_centered_rect(1000, 600).getRect()
            ),
            possave=functools.partial(globalconfig.__setitem__, "setting_geo_2"),
        )
        self.setWindowIcon(qtawesome.icon("fa.gear"))
        self._fluent_title_bar = FluentTitleBar(self)
        self._fluent_title_bar.setNavButtonVisible(False)
        self._fluent_title_bar.navToggleRequested.connect(self._toggle_fluent_nav)
        self.setMenuWidget(self._fluent_title_bar)
        self.setProperty("fluentFrameless", True)
        self.installEventFilter(self)
        self.isfirst = True
        registrhotkeys(self)
        gobject.base.settin_ui_showsignal.connect(self.showsignal)

    def _toggle_fluent_nav(self):
        if getattr(self, "tab_widget", None) is not None and hasattr(
            self.tab_widget, "toggleNavigation"
        ):
            self.tab_widget.toggleNavigation()

    def hitTestWidgets(self):
        bar = self._fluent_title_bar
        if bar is None:
            return []
        return [bar.navButton(), bar.minButton(), bar.maxButton(), bar.closeButton()]

    def showEvent(self, e: QShowEvent):
        if self.isfirst:
            self.isfirst = False
            self.firstshow()
        super().showEvent(e)

    def firstshow(self):
        self.setMinimumSize(560, 360)
        self.setWindowTitleWithVersionWithUserconfig("设置 (Lite)")

        display_children = display_nav_children(self)
        transopti_children = transopti_nav_children(self)
        self.tab_widget, do = makesubtab_lazy(
            ["核心设置", "显示设置", "文本处理", "快捷按键", "关于软件"],
            [
                functools.partial(_setTabOne_lite, self),
                display_children[0][1],
                transopti_children[0][1],
                functools.partial(setTab_quick, self),
                functools.partial(setTab_about, self),
            ],
            klass=FluentTabWidget,
            delay=True,
            bare=False,
        )
        self.setCentralWidget(self.tab_widget)
        do()
        self.tab_widget.addNavChildPage(
            "显示设置",
            display_children[0][0],
            display_children[0][1],
            page_index=self.tab_widget.navPageIndex("显示设置"),
        )
        for _title, _func in display_children[1:]:
            self.tab_widget.addNavChildPage("显示设置", _title, _func)
        self.tab_widget.addNavChildPage(
            "文本处理",
            transopti_children[0][0],
            transopti_children[0][1],
            page_index=self.tab_widget.navPageIndex("文本处理"),
        )
        for _title, _func in transopti_children[1:]:
            self.tab_widget.addNavChildPage("文本处理", _title, _func)
        self.tab_widget.adjust_list_widget_width()
        self.tab_widget.nav.navigationExpandedChanged.connect(
            lambda exp: globalconfig.__setitem__("setting_nav_collapsed", not exp)
        )
        self.tab_widget.setNavigationExpanded(
            not globalconfig.get("setting_nav_collapsed", False), animated=False
        )
        self.tab_widget.setCurrentIndex(0)


# ==================== 轻量化内存滚轮历史 ====================

class HistoryHelper:
    class singlehistory:
        def __init__(self, text: str):
            self.text = text

    def __init__(self):
        self.record: "OrderedDict[uuid.UUID, HistoryHelper.singlehistory]" = OrderedDict()
        self.viewptr = -1

    def appendtext(self, uid, text):
        self.viewptr = -1
        self.record[uid] = HistoryHelper.singlehistory(text)

    def get_offset(self, offset: int):
        to = self.viewptr + offset
        if to >= 0 or to < -len(self.record):
            return None
        self.viewptr = to
        pos = len(self.record) + to
        return next(islice(self.record.values(), pos, pos + 1))


# ==================== 新主控 BASEOBJECT ====================

class BASEOBJECT(QObject):
    # 保留界面/子模块可能连接到的信号
    setstylesheetsignal = pyqtSignal()
    safeinvokefunction = pyqtSignal(object)
    setimage = pyqtSignal(QImage)
    setresult = pyqtSignal(object)
    voicelistsignal = pyqtSignal(object)
    portconflict = pyqtSignal(str)
    thresholdsett2 = pyqtSignal(str)
    thresholdsett1 = pyqtSignal(str)
    progresssignal2 = pyqtSignal(str, int)
    progresssignal3 = pyqtSignal(int)
    progresssignal4 = pyqtSignal(str, int)
    versiontextsignal = pyqtSignal(str)
    clipboardcallback = pyqtSignal(bool, str)
    hover_search_word = pyqtSignal(dict)
    settin_ui_showsignal = pyqtSignal()
    showandsolvesig = pyqtSignal(str, str)
    selecthookbuttonstatus = pyqtSignal(bool)
    backtransparentstatus = pyqtSignal(bool)
    backtransparentstatus_2 = pyqtSignal(bool)
    show_fany_switch = pyqtSignal(bool)
    show_original_switch = pyqtSignal(bool)
    sourceswitchs = pyqtSignal(str, bool)
    fenyinsettings = pyqtSignal(bool)
    fencisettings = pyqtSignal(bool)
    dispatch_translate = pyqtSignal(str, str)
    createimageviewsig = pyqtSignal(QWidget)
    switchtotspage = pyqtSignal()
    RichMessageBox = pyqtSignal(object)
    starttranslatefiles = pyqtSignal(list)
    ocr_search_word_save_image = pyqtSignal(QImage)
    llamacppstatus = pyqtSignal(int)
    llamacppstdout = pyqtSignal(str)
    llamacppstdoutstatus = pyqtSignal(dict)
    llamacppcurrversion = pyqtSignal(object)
    llamacpparchcheck = pyqtSignal(object)
    llamacppdownloadprogress = pyqtSignal(str, str, object, object)
    llamacppdownloadcheck = pyqtSignal(int)
    llamacppposttask = pyqtSignal(str, object)
    wheelhistory = pyqtSignal(int)
    switchdisplayengine = pyqtSignal(str)
    ocr_inplace_switch = pyqtSignal(bool)
    ocr_style_sync = pyqtSignal(str)
    ocr_mousetransp_sync = pyqtSignal(bool)
    webview_loadext_sync = pyqtSignal(bool)

    def connectsignal(self, signal: pyqtBoundSignal, callback):
        if signal in self.__cachesignal:
            signal.disconnect()
            callback(*self.__cachesignal[signal])
        elif signal in self.__cachesignal2:
            signal.disconnect()
            for arg in self.__cachesignal2[signal]:
                callback(*arg)
        signal.connect(callback)

    def __connect_internal_all(self, signal: pyqtBoundSignal):
        self.__cachesignal2[signal] = []
        signal.connect(functools.partial(self.__connect_internal_2, signal))

    def __connect_internal_2(self, signal, *arg):
        self.__cachesignal2[signal].append(arg)

    def __connect_internal(self, signal: pyqtBoundSignal):
        signal.connect(functools.partial(self.__connect_internal_1, signal))

    def __connect_internal_1(self, signal, *arg):
        self.__cachesignal[signal] = arg

    def __safeinvoke(self, fobj):
        try:
            fobj()
        except:
            print_exc()

    def initsignals(self):
        self.__cachesignal = {}
        self.__cachesignal2 = {}
        self.__connect_internal(self.switchdisplayengine)
        self.__connect_internal(self.showandsolvesig)
        self.__connect_internal(self.versiontextsignal)
        self.safeinvokefunction.connect(self.__safeinvoke)
        self.setstylesheetsignal.connect(self.setcommonstylesheet)
        self.createimageviewsig.connect(self.createimageview)
        self.RichMessageBox.connect(
            lambda _: RichMessageBox(gobject.base.focusWindow, *_)
        )
        self.wheelhistory.connect(self.__wheelhistory)

    def __wheelhistory(self, offset: int):
        if not globalconfig.get("enable_wheel_history", True):
            return
        hist = self.history.get_offset(offset)
        if not hist:
            return
        self.currenttext = self.currenttext_raw = hist.text
        self.translation_ui.displayraw1.emit(hist.text, False, False)

    def __init__(self) -> None:
        super().__init__()
        self.initsignals()
        self.willshutdown = False
        self.history = HistoryHelper()
        self.currentisdark = None
        self.update_avalable = False
        self.isrunning = True

        # 不使用的模块全部空置，防止旧代码引用报错
        self.translators = {}
        self.cishus = {}
        self.specialreaders = {}
        self.outputers = {}
        self._internal_reader = None
        self.reader_uid = None
        self.mecab_ = None
        self.audioplayer = _NoOp()
        self.service = _NoOp()
        self.transhis = _NoOp()
        self.searchwordW = _NoOp()
        self.WordViewTooltip = _NoOp()

        self.textsource_p = None
        self.currenttext = ""
        self.currenttext_raw = ""
        self.statusok = True
        self.currenttranslate = ""
        self.currenttranslate_1 = ""
        self.latest_is_origin = True
        self.currentsignature = None
        self.solvegottextlock = threading.Lock()
        self.processmethods = []
        self.AttachProcessDialog = None
        self.edittextui = None
        self.edittextui_cached = None
        self.notifyonce = set()
        self.__hwnd = None
        self.gameuid = 0
        self.autoswitchgameuid = True
        self.istriggertoupdate = False

    def createimageview(self, parent):
        m = LDialog(parent, Qt.WindowType.WindowCloseButtonHint)
        m.setWindowTitle("微信赞赏码")
        lb = pixmapviewer()
        l = QHBoxLayout(m)
        l.addWidget(lb)
        lb.showpixmap(QPixmap.fromImage(QImage("files/static/zan.jpg")))
        m.resize(350, 350)
        m.exec()

    # ---- 空桩兼容方法（给 hotkey / translatorUI 占位） ----
    @property
    def reader(self):
        return None

    def prepare(self, *a, **kw):
        pass

    def startxiaoxueguan(self, *a, **kw):
        pass

    def startmecab(self, *a, **kw):
        pass

    def startreader(self, *a, **kw):
        pass

    def readcurrent(self, *a, **kw):
        pass

    def read_text(self, *a, **kw):
        pass

    def serviceinit(self, *a, **kw):
        pass

    def clickwordcallback(self, *a, **kw):
        pass

    def maybeneedtranslateshowhidetranslate(self, *a, **kw):
        pass

    def displayinfomessage(self, text, infotype):
        if infotype in ("<msg_info_refresh>", "<msg_error_Origin>"):
            self.translation_ui.displaystatus.emit(text, TextType.Info)

    def parsehira(self, text: str):
        return []

    # ---- 文本前后处理 & 核心流转（Hook -> POSTSOLVE -> 悬浮窗 + SQLite） ----
    @threader
    def safeloadprocessmodels(self):
        for item in static_data["transoptimi"]:
            name = item["name"]
            try:
                checkpath = "LunaTranslator/transoptimi/" + name + ".py"
                if not os.path.exists(checkpath):
                    continue
                Process = importlib.import_module("transoptimi." + name).Process

                def __(kls, _name):
                    class klass(kls):
                        @property
                        def using(self):
                            if "using_X" in dir(self):
                                try:
                                    return self.using_X
                                except:
                                    return False
                            return checkpostusing(_name)
                    return klass()

                self.processmethods.append({"name": name, "object": __(Process, name)})
            except:
                print_exc()

    def solvebeforetrans(self, content):
        contexts = []
        for method in self.processmethods:
            context = None
            try:
                if method["object"].using and "process_before" in dir(method["object"]):
                    _ = method["object"].process_before(content)
                    if isinstance(_, tuple):
                        content, context = _
                    else:
                        content = _
            except:
                print_exc()
            contexts.append(context)
        return content, contexts

    def updaterawtext(self, text):
        self.currenttext = text
        self.currenttext_raw = text
        self.statusok = False
        self.latest_is_origin = True
        self.translation_ui.displayraw2.emit(text)

    def textgetmethod(
        self,
        text,
        is_auto_run=True,
        isFromHook=False,
        statusok=True,
        isRefresh=False,
        skippreprocess=False,
        **kwargs,
    ):
        with self.solvegottextlock:
            self.textgetmethod_1(
                text,
                is_auto_run=is_auto_run,
                isFromHook=isFromHook,
                statusok=statusok,
                isRefresh=isRefresh,
                skippreprocess=skippreprocess,
            )

    def textgetmethod_1(
        self,
        text: str,
        is_auto_run=True,
        isFromHook=False,
        statusok=True,
        isRefresh=False,
        skippreprocess=False,
    ):
        if not text or not text.strip():
            return
        if is_auto_run and text == self.currenttext_raw and statusok == self.statusok:
            return
        origin = text
        currentsignature = uuid.uuid4() if not isRefresh else self.currentsignature
        try:
            text = POSTSOLVE(
                text,
                isEx=False,
                isFromHook=isFromHook,
                skippreprocess=skippreprocess,
            )
            # 如果你也想让「文本处理 -> 翻译优化」(transoptimi) 直接处理 Hook 原文，取消下一行注释：
            # text, _ = self.solvebeforetrans(text)
            gobject.base.showandsolvesig.emit(origin, text)
            if not text or not text.strip():
                return
        except Exception as e:
            self.translation_ui.displaystatusklass.emit(
                stringfyerror(e), TextType.Error_origin, None
            )
            return

        if is_auto_run and text == self.currenttext and statusok == self.statusok:
            return
        self.currentsignature = currentsignature
        if is_auto_run and (
            len(text) < globalconfig["minlength"]
            or len(text) > globalconfig["maxlength"]
        ):
            if len(text) > globalconfig["maxlength"]:
                text = text[: globalconfig["maxlength"]] + "……"
            self.translation_ui.displayraw1.emit(text, False, is_auto_run)
            return

        if not isRefresh:
            self.currenttext = text
            self.currenttext_raw = origin
            self.statusok = statusok
            self.latest_is_origin = True

        self.translation_ui.displayraw1.emit(text, False, is_auto_run)
        self.history.appendtext(currentsignature, text)
        if statusok and not isRefresh:
            try:
                self.textsource.sqlqueueput((text, origin))
            except:
                pass

    # ---- Hook / 窗口 / 游戏管理 ----
    @property
    def textsource(self):
        return self.textsource_p

    @textsource.setter
    def textsource(self, _):
        if _ is None:
            if self.textsource_p:
                try:
                    self.textsource_p.endX()
                except:
                    print_exc()
            self.autoswitchgameuid = True
            self.hwnd = None
            self.gameuid = 0
        self.textsource_p = _

    @property
    def hwnd(self):
        return self.__hwnd

    @hwnd.setter
    def hwnd(self, __hwnd):
        self.__hwnd = __hwnd
        if not __hwnd:
            self.translation_ui.processismuteed = False
            self.translation_ui.isbindedwindow = False
            self.translation_ui.refreshtooliconsignal.emit()
            if self.autoswitchgameuid:
                self.gameuid = 0
        else:
            _pid = windows.GetWindowThreadProcessId(__hwnd)
            if _pid:
                try:
                    NativeUtils.MonitorPidVolume(_pid)
                except:
                    print_exc()
                self.translation_ui.isbindedwindow = True
                self.translation_ui.refreshtooliconsignal.emit()
                try:
                    if self.autoswitchgameuid:
                        gameuid, _ = findgameuidofpath(NativeUtils.GetProcessFileName(_pid))
                        if gameuid:
                            self.gameuid = gameuid
                except:
                    print_exc()
            else:
                if self.autoswitchgameuid:
                    self.gameuid = 0
        if self.textsource:
            self.textsource.hwndChanged(__hwnd)
        if globalconfig.get("keepontop", True):
            self.translation_ui.settop()

    @tryprint
    def selectprocess(self, selectedp, title):
        pids, pexe, hwnd = selectedp
        if len(NativeUtils.collect_running_pids(pids)) == 0:
            return
        if not title:
            title = windows.GetWindowText(hwnd)
        gameuid, reflist = findgameuidofpath(pexe)
        if gameuid:
            if not globalconfig.get("startgamenototop", True):
                idx = reflist.index(gameuid)
                reflist.insert(0, reflist.pop(idx))
        else:
            gameuid = find_or_create_uid(savehook_new_list, pexe, title)
            savehook_new_list.insert(0, gameuid)
        self.textsource.start(hwnd, pids, pexe, gameuid, autostart=False)

    def starttextsource(self, use=None, checked=True):
        # 强制仅启用 texthook，不加载 OCR/剪贴板/语音识别
        globalconfig["sourcestatus2"]["texthook"]["use"] = True
        self.translation_ui.showhidestate = False
        self.translation_ui.refreshtooliconsignal.emit()
        self.translation_ui.set_color_transparency()
        self.translation_ui.adjustbuttons()
        gobject.base.selecthookbuttonstatus.emit(True)
        self.textsource = None
        if checked:
            self.textsource = texthook()

    def maybesetedittext(self, text):
        self.edittextui_cached = text

    def createedittextui(self):
        pass

    def safecloseattachprocess(self):
        if self.AttachProcessDialog:
            try:
                self.AttachProcessDialog.close()
            except:
                pass

    def createattachprocess(self):
        try:
            self.AttachProcessDialog = AttachProcessDialog(
                self.commonstylebase, self.selectprocess, self.hookselectdialog
            )
            if self.AttachProcessDialog:
                self.AttachProcessDialog.show()
        except:
            print_exc()

    # ---- UI / 托盘 / 主题 / 事件过滤 ----
    def aboutlinkclicked(self, link, parent):
        if link.startswith("OPEN-"):
            return os.startfile(unquote(link[5:]))
        if link == "WEIXIN":
            return self.createimageviewsig.emit(parent)
        if link == "/":
            link = dynamiclink("", docs=True)
        os.startfile(link)

    def __dontshowintaborsetbackdrop(self, widget: QWidget):
        return (
            Qt.WindowType.FramelessWindowHint & widget.windowFlags()
            == Qt.WindowType.FramelessWindowHint
        )

    def setdarkandbackdrop(self, widget, dark):
        ismenulist = isinstance(widget, (QMenu, PopupWidget)) or (type(widget) == QFrame)
        if (not ismenulist) and self.__dontshowintaborsetbackdrop(widget):
            return
        if not ismenulist:
            NativeUtils.SetTheme(int(widget.winId()), dark, 3)

    def setshowintab_checked(self, widget):
        try:
            self.translation_ui
        except:
            return
        if widget == self.translation_ui:
            NativeUtils.SetWindowInTaskbar(
                int(widget.winId()), globalconfig.get("showintab", False), True
            )
            return
        if self.__dontshowintaborsetbackdrop(widget) or isinstance(widget, (QMenu, QFrame)):
            return
        if isinstance(widget, QWidget) and widget.parent() is None and len(widget.children()) == 0:
            return
        NativeUtils.SetWindowInTaskbar(
            int(widget.winId()), globalconfig.get("showintab_sub", True), False
        )

    def giveupfocus_checked(self, widget: QWidget):
        try:
            self.translation_ui
        except:
            return
        func = lambda: (
            windows.WindowFocus.giveup(widget.winId())
            if gobject.tempconfig.get("giveupfocus", False)
            else windows.WindowFocus.retrieve(widget.winId())
        )
        if widget == self.translation_ui:
            func()
            return
        if self.__dontshowintaborsetbackdrop(widget) or isinstance(widget, (QMenu, QFrame)):
            return
        if isinstance(widget, QWidget) and widget.parent() is None and len(widget.children()) == 0:
            return
        func()

    def createmenu1(self):
        trayMenu = QMenu(self.commonstylebase)
        showAction = LAction("显示", trayMenu)
        showAction.triggered.connect(self.translation_ui.show_)
        showcenter = LAction("屏幕中间显示__", trayMenu)
        showcenter.triggered.connect(
            lambda: (
                self.translation_ui.setGeometry(
                    create_centered_rect(self.translation_ui.width(), self.translation_ui.height())
                ),
                self.translation_ui.show_(),
            )
        )
        settingAction = LAction(qtawesome.icon("fa.gear"), "设置", trayMenu)
        settingAction.triggered.connect(gobject.base.settin_ui_showsignal)
        quitAction = LAction(qtawesome.icon("fa.times"), "退出", trayMenu)
        quitAction.triggered.connect(self.translation_ui.close)
        trayMenu.addAction(showAction)
        trayMenu.addAction(settingAction)
        trayMenu.addAction(showcenter)
        trayMenu.addSeparator()
        trayMenu.addAction(quitAction)
        return trayMenu

    def inittray(self):
        self.tray = QSystemTrayIcon()
        self.tray.setToolTip("LunaTranslator Lite")
        self.tray.setIcon(getExeIcon(os.path.abspath("LunaTranslator.exe")))
        self.tray.setContextMenu(self.createmenu1())
        self.tray.activated.connect(
            lambda reason: self.translation_ui.showhideui()
            if reason == QSystemTrayIcon.ActivationReason.Trigger
            else None
        )
        self.trayclicked = print
        self.tray.messageClicked.connect(lambda: self.trayclicked())
        self.tray.show()

    def showtraymessage(self, title, message, callback):
        self.trayclicked = callback
        try:
            self.tray.showMessage(title, message, getExeIcon(getcurrexe()))
        except:
            self.tray.showMessage(title, message, QSystemTrayIcon.MessageIcon.NoIcon)

    def destroytray(self):
        self.tray.hide()
        self.tray = None

    def setshowintab(self):
        for widget in QApplication.topLevelWidgets():
            self.setshowintab_checked(widget)

    def giveupfocus(self):
        gobject.tempconfig["giveupfocus"] = not gobject.tempconfig.get("giveupfocus", False)
        for widget in QApplication.topLevelWidgets():
            self.giveupfocus_checked(widget)

    def setcommonstylesheet(self):
        dark = nowisdark()
        qtawesome.isdark = dark
        if self.currentisdark != dark:
            self.currentisdark = dark
            for widget in QApplication.allWidgets():
                QApplication.postEvent(widget, DarkLightChangedEvent(dark))
            for widget in QApplication.topLevelWidgets():
                self.setdarkandbackdrop(widget, dark)
        gui.fluent.apply_fluent_style(dark)

    def get_font_default(self, lang: Languages, issetting: bool) -> str:
        t = "setting_font_type_default" if issetting else "font_type_default"
        l = lang if lang in static_data[t].keys() else "default"
        fontlist = static_data[t][l]
        if isinstance(fontlist, dict):
            fontlist = fontlist.get(("normal", "xp")[sys_le_xp], [])
        for font in fontlist:
            if QFont(font).exactMatch():
                return font
        return QFontDatabase.systemFont(QFontDatabase.SystemFont.GeneralFont).family()

    def parsedefaultfont(self):
        for k in ["fonttype", "fonttype2"]:
            if not ui_settings.get(k, ""):
                l = Languages.Japanese if k == "fonttype" else getlanguse()
                gobject.tempconfig[k] = self.get_font_default(l, False)

    def loadui(self, startwithgameuid):
        QApplication.instance().installEventFilter(self)
        self.parsedefaultfont()
        self.loadmetadatas()

        self.translation_ui = TranslatorWindow()
        NativeUtils.SetWindowInTaskbar(
            int(self.translation_ui.winId()), globalconfig.get("showintab", False), True
        )
        if not globalconfig.get("startupautohide", False):
            self.translation_ui.show()
        self.translation_ui.aftershowdosomething()
        self.mainuiloadafter()
        startgame(startwithgameuid)

    def mainuiloadafter(self):
        self.WindowMessageCallback_ptr = NativeUtils.WindowMessageCallback_t(
            self.WindowMessageCallback
        )
        self.WinEventHookCALLBACK_ptr = NativeUtils.WinEventHookCALLBACK_t(
            self.WinEventHookCALLBACK
        )
        NativeUtils.globalmessagelistener(
            self.WinEventHookCALLBACK_ptr, self.WindowMessageCallback_ptr
        )
        self.MonitorPidVolume_callback = NativeUtils.MonitorPidVolume_callback_t(
            self.MonitorPidVolume_callback_f
        )
        NativeUtils.StartMonitorVolume(self.MonitorPidVolume_callback)

        self.safeloadprocessmodels()

        class commonstylebase(QWidget):
            pass

        self.commonstylebase = commonstylebase(self.translation_ui)
        self.setcommonstylesheet()
        self.settin_ui = SettingLite(self.commonstylebase)
        self.hookselectdialog = hookselect(self.commonstylebase)
        self.starttextsource()
        self.inittray()
        self.somedatabase = somedatabase()

        font = QFont()
        font.setFamily(self.get_font_default(getlanguse(), True))
        font.setPixelSize(13)
        QApplication.instance().setFont(font)

    @property
    def focusWindow(self):
        _ = QApplication.activeWindow()
        return _ if _ else self.commonstylebase

    def WinEventHookCALLBACK(self, event, hwnd, idObject):
        try:
            if event == windows.EVENT_SYSTEM_FOREGROUND:
                self.translation_ui.checksettop()
            myhwnd = self.hwnd
            if not myhwnd:
                return
            if event == windows.EVENT_OBJECT_DESTROY and idObject == windows.OBJID_WINDOW:
                if hwnd == myhwnd:
                    self.hwnd = None
        except:
            print_exc()

    def MonitorPidVolume_callback_f(self, mute):
        self.translation_ui.processismuteed = mute
        self.translation_ui.refreshtooliconsignal.emit()

    def WindowMessageCallback(self, msg: UINT, value1: WPARAM, value2: LPARAM):
        if msg == 0:
            if ui_settings.get("darklight2", 0) == 0:
                self.setstylesheetsignal.emit()
        elif msg == 1:
            running = value1 or value2
            self.translation_ui.checksettop()
            self.translation_ui.magpiecallback.emit(running)
        elif msg == 2:
            self.translation_ui.closesignal.emit()
        elif msg == 4:
            self.showtraymessage("Magpie", cast(value2, c_wchar_p).value, lambda: 1)
        elif msg == 5:
            magpie_config.update(json.loads(cast(value2, c_wchar_p).value))
        elif msg == -1:
            self.willshutdown = True
            _ = NativeUtils.SimpleCreateMutex("LUNASAVECONFIGUPDATE")
            if windows.GetLastError() != windows.ERROR_ALREADY_EXISTS:
                saveallconfig()
        elif msg == 6:
            strings = {
                "Message_ScalingFailed": "缩放失败",
                "Message_CreateFenceFailed": "当前显卡不支持 ID3D11Device5::CreateFence，请尝试切换显卡或更新驱动。",
                "Message_CaptureFailed": "无法捕获这个窗口，请尝试切换捕获方式。",
                "Message_ScalingFailedGeneral": "详情请参阅日志。",
                "Message_BannedInWindowedMode": "不支持窗口模式缩放这个窗口。",
                "Message_InvalidCropping": "无法应用自定义裁剪。",
                "Message_LowIntegrityLevel": "Magpie 需要以管理员身份运行才能缩放这个窗口。",
                "Message_Maximized": "已禁止缩放最大化或全屏的窗口。你可以在主页里更改这个行为。",
                "Message_InvalidSourceWindow": "不支持缩放这个窗口。",
                "Message_WindowedDesktopDuplication": "Desktop Duplication 捕获不支持窗口模式缩放。",
                "Message_Windowed3DGameMode": "3D 游戏模式下不支持窗口模式缩放。",
                "Message_TouchSupport": "启用触控支持失败。",
                "Message_InvalidScalingMode": "缩放模式无效。",
            }
            title = strings.get(cast(value1, c_wchar_p).value, "")
            msg_s = strings.get(cast(value2, c_wchar_p).value, "")
            self.RichMessageBox.emit((_TR(title if title else "错误"), _TR(msg_s)))

    def _dowhenwndcreate(self, obj):
        if not isinstance(obj, QWidget):
            return
        hwnd = obj.winId()
        if not hwnd:
            return
        windows.SetProp(int(obj.winId()), "Magpie.ToolWindow", windows.HANDLE(1))
        self.setshowintab_checked(obj)
        self.giveupfocus_checked(obj)
        if self.currentisdark is not None:
            self.setdarkandbackdrop(obj, self.currentisdark)

    def eventFilter(self, obj: QObject, event: QEvent):
        if event.type() == QEvent.Type.LanguageChange:
            if "updatelangtext" in dir(obj):
                obj.updatelangtext()
        elif event.type() == QEvent.Type.WinIdChange:
            self._dowhenwndcreate(obj)
        return False

    def loadmetadatas(self):
        for k in globalconfig["metadata"]:
            try:
                targetmod[k] = importlib.import_module("metadata." + k).searcher(k)
            except:
                print_exc()