#!/usr/bin/env python3
"""
剪贴板历史管理器 - TUI 版本
使用 Textual 构建现代化的终端用户界面
"""

import asyncio
import ctypes
import ctypes.wintypes
import json
import os
import threading
import time

try:
    import psutil
    _HAS_PSUTIL = True
except ImportError:
    _HAS_PSUTIL = False
from datetime import datetime, timedelta
from pathlib import Path
from typing import Callable, List, Optional

import pyperclip


# ---------------------------------------------------------------------------
# Win32 原生剪贴板监听（WM_CLIPBOARDUPDATE，零轮询）
# ---------------------------------------------------------------------------

_WM_CLIPBOARDUPDATE = 0x031D
_WM_QUIT = 0x0012
_HWND_MESSAGE = ctypes.wintypes.HWND(-3)
_WNDPROCTYPE = ctypes.WINFUNCTYPE(
    ctypes.c_long,
    ctypes.wintypes.HWND,
    ctypes.c_uint,
    ctypes.wintypes.WPARAM,
    ctypes.wintypes.LPARAM,
)


class _WNDCLASSW(ctypes.Structure):
    _fields_ = [
        ("style",         ctypes.c_uint),
        ("lpfnWndProc",   _WNDPROCTYPE),
        ("cbClsExtra",    ctypes.c_int),
        ("cbWndExtra",    ctypes.c_int),
        ("hInstance",     ctypes.wintypes.HINSTANCE),
        ("hIcon",         ctypes.wintypes.HICON),
        ("hCursor",       ctypes.wintypes.HANDLE),
        ("hbrBackground", ctypes.wintypes.HBRUSH),
        ("lpszMenuName",  ctypes.wintypes.LPCWSTR),
        ("lpszClassName", ctypes.wintypes.LPCWSTR),
    ]


def _start_clipboard_listener(on_change: Callable[[], None]) -> Callable[[], None]:
    """
    在 daemon 线程里创建隐藏消息窗口并注册剪贴板监听。
    剪贴板每次变化时调用 on_change()（在该线程中）。
    返回 stop() 函数，调用后退出消息循环并销毁窗口。
    """
    user32   = ctypes.windll.user32
    kernel32 = ctypes.windll.kernel32
    _hwnd: list[int] = [0]

    def _wnd_proc(hwnd, msg, wparam, lparam):
        if msg == _WM_CLIPBOARDUPDATE:
            on_change()
        return user32.DefWindowProcW(hwnd, msg, wparam, lparam)

    _wnd_proc_c = _WNDPROCTYPE(_wnd_proc)   # 必须保持引用，防止 GC

    def _thread_main():
        hinstance  = kernel32.GetModuleHandleW(None)
        class_name = "TuiClipboardListener"

        wc = _WNDCLASSW()
        wc.lpfnWndProc  = _wnd_proc_c
        wc.hInstance    = hinstance
        wc.lpszClassName = class_name
        user32.RegisterClassW(ctypes.byref(wc))

        hwnd = user32.CreateWindowExW(
            0, class_name, None, 0,
            0, 0, 0, 0,
            _HWND_MESSAGE, None, hinstance, None,
        )
        _hwnd[0] = hwnd
        user32.AddClipboardFormatListener(hwnd)

        msg = ctypes.wintypes.MSG()
        while user32.GetMessageW(ctypes.byref(msg), None, 0, 0) > 0:
            user32.TranslateMessage(ctypes.byref(msg))
            user32.DispatchMessageW(ctypes.byref(msg))

        user32.RemoveClipboardFormatListener(hwnd)
        user32.DestroyWindow(hwnd)
        user32.UnregisterClassW(class_name, hinstance)

    t = threading.Thread(target=_thread_main, daemon=True)
    t.start()

    def stop():
        if _hwnd[0]:
            ctypes.windll.user32.PostMessageW(_hwnd[0], _WM_QUIT, 0, 0)

    return stop
from textual import work
from textual.app import App, ComposeResult
from textual.screen import ModalScreen
from textual.containers import Container, Horizontal, Vertical, ScrollableContainer
from textual.widgets import (
    Header,
    Footer,
    Input,
    Button,
    Static,
    Label,
    DataTable,
    RadioButton,
    RadioSet,
    TextArea,
)
from textual.binding import Binding
from textual.reactive import reactive

class ClipboardItem:
    """剪贴板项数据模型"""
    
    EXPIRY_HOURS = 24

    def __init__(
        self,
        content: str,
        timestamp: Optional[datetime] = None,
        is_favorite: bool = False,
        expiry_date: Optional[datetime] = None,
    ):
        self.id = datetime.now().timestamp()
        self.content = content
        self.timestamp = timestamp or datetime.now()
        self.is_favorite = is_favorite
        if expiry_date is not None:
            self.expiry_date = expiry_date
        else:
            self.expiry_date = self.timestamp + timedelta(hours=self.EXPIRY_HOURS)
    
    @property
    def preview(self) -> str:
        """内容预览（智能截断）"""
        # 移除多余的空白字符
        content = ' '.join(self.content.split())
        
        # 限制长度
        max_length = 60
        if len(content) > max_length:
            return content[:max_length] + '...'
        return content
    
    @property
    def short_preview(self) -> str:
        """短预览（用于表格显示）"""
        # 移除所有换行和多余空白
        content = ' '.join(self.content.split())
        
        # 更短的截断
        max_length = 50
        if len(content) > max_length:
            return content[:max_length] + '...'
        return content
    
    def first_line(self, max_length: int = 60) -> str:
        """获取第一行内容，截断到 max_length 字符"""
        lines = self.content.split('\n')
        first = lines[0].strip()
        if len(first) > max_length:
            return first[:max_length] + '...'
        elif len(lines) > 1:
            return first + ' ...'
        return first
    
    @property
    def time_ago(self) -> str:
        """相对时间"""
        delta = datetime.now() - self.timestamp
        
        if delta.total_seconds() < 60:
            return "刚刚"
        elif delta.total_seconds() < 3600:
            return f"{int(delta.total_seconds() / 60)}分钟前"
        elif delta.total_seconds() < 86400:
            return f"{int(delta.total_seconds() / 3600)}小时前"
        elif delta.days < 7:
            return f"{delta.days}天前"
        else:
            return self.timestamp.strftime("%m-%d %H:%M")
    
    @property
    def expiry_info(self) -> str:
        """过期信息"""
        if not self.expiry_date:
            return ""
        
        remaining = self.expiry_date - datetime.now()
        if remaining.total_seconds() <= 0:
            return "已过期"
        elif remaining.days > 1:
            return f"⏱️ {remaining.days}天后过期"
        elif remaining.total_seconds() > 3600:
            return f"⏱️ {int(remaining.total_seconds() / 3600)}小时后过期"
        else:
            return f"⏱️ {int(remaining.total_seconds() / 60)}分钟后过期"
    
    def is_expired(self) -> bool:
        """检查是否已过期（收藏项永不过期）"""
        if self.is_favorite or not self.expiry_date:
            return False
        return datetime.now() > self.expiry_date
    
    def to_dict(self) -> dict:
        """转换为字典"""
        return {
            'id': self.id,
            'content': self.content,
            'timestamp': self.timestamp.isoformat(),
            'is_favorite': self.is_favorite,
            'expiry_date': self.expiry_date.isoformat() if self.expiry_date else None,
        }
    
    @classmethod
    def from_dict(cls, data: dict) -> 'ClipboardItem':
        """从字典创建"""
        item = cls(
            content=data['content'],
            timestamp=datetime.fromisoformat(data['timestamp']),
            is_favorite=data.get('is_favorite', False),
            expiry_date=datetime.fromisoformat(data['expiry_date']) if data.get('expiry_date') else None,
        )
        item.id = data['id']
        return item


class DataManager:
    """数据持久化管理"""

    DEFAULT_PREVIEW_WIDTH = 60
    MIN_PREVIEW_WIDTH = 20
    MAX_PREVIEW_WIDTH = 200

    def __init__(self):
        self.data_dir = Path.home() / '.clipboard_manager'
        self.data_dir.mkdir(exist_ok=True)
        self.data_file   = self.data_dir / 'history.json'
        self.config_file = self.data_dir / 'config.json'

    # ---- config ----

    def load_config(self) -> dict:
        if not self.config_file.exists():
            return {}
        try:
            with open(self.config_file, 'r', encoding='utf-8') as f:
                return json.load(f)
        except Exception:
            return {}

    def save_config(self, config: dict):
        try:
            with open(self.config_file, 'w', encoding='utf-8') as f:
                json.dump(config, f, ensure_ascii=False, indent=2)
        except Exception:
            pass

    def load_preview_width(self) -> int:
        return int(self.load_config().get('preview_width', self.DEFAULT_PREVIEW_WIDTH))

    def save_preview_width(self, width: int):
        config = self.load_config()
        config['preview_width'] = width
        self.save_config(config)

    def load_theme(self) -> str:
        """加载主题偏好，默认 textual-dark"""
        return self.load_config().get('theme', 'textual-dark')

    def save_theme(self, theme: str):
        config = self.load_config()
        config['theme'] = theme
        self.save_config(config)

    # ---- items ----

    def load_items(self) -> List[ClipboardItem]:
        """加载历史记录"""
        if not self.data_file.exists():
            return []
        try:
            with open(self.data_file, 'r', encoding='utf-8') as f:
                data = json.load(f)
                return [ClipboardItem.from_dict(item) for item in data]
        except Exception as e:
            print(f"加载数据失败: {e}")
            return []

    def save_items(self, items: List[ClipboardItem]):
        """保存历史记录"""
        try:
            with open(self.data_file, 'w', encoding='utf-8') as f:
                data = [item.to_dict() for item in items]
                json.dump(data, f, ensure_ascii=False, indent=2)
        except Exception as e:
            print(f"保存数据失败: {e}")


class DetailViewScreen(ModalScreen):
    """内容详情查看对话框"""
    
    BINDINGS = [
        Binding("escape", "dismiss", "关闭"),
        Binding("q", "dismiss", "关闭"),
        Binding("c", "copy_content", "复制"),
    ]
    
    CSS = """
    DetailViewScreen {
        align: center middle;
    }
    
    #detail-container {
        width: 90%;
        height: 80%;
        background: $surface;
        border: thick $primary;
        padding: 1;
    }
    
    #detail-header {
        height: 3;
        background: $boost;
        padding: 0 1;
    }
    
    #detail-content {
        height: 1fr;
        border: solid $primary;
        padding: 1;
    }
    
    #detail-footer {
        height: 3;
        background: $panel;
        padding: 0 1;
    }
    
    TextArea {
        height: 100%;
    }
    """
    
    def __init__(self, item: ClipboardItem):
        super().__init__()
        self.item = item
    
    def compose(self) -> ComposeResult:
        with Container(id="detail-container"):
            # 标题
            with Container(id="detail-header"):
                favorite = "⭐ 已收藏" if self.item.is_favorite else "☆ 未收藏"
                yield Label(f"内容详情 - {favorite} - {self.item.time_ago}")
            
            # 内容区域
            with ScrollableContainer(id="detail-content"):
                text_area = TextArea(self.item.content, read_only=True)
                text_area.show_line_numbers = False
                yield text_area
            
            # 底部信息
            with Container(id="detail-footer"):
                info_parts = [
                    f"长度: {len(self.item.content)} 字符",
                    f"行数: {len(self.item.content.splitlines())} 行",
                ]
                yield Label(" | ".join(info_parts))
    
    def action_dismiss(self):
        """关闭对话框"""
        self.dismiss()
    
    def action_copy_content(self):
        """复制内容"""
        try:
            pyperclip.copy(self.item.content)
            self.app.update_status(f"✓ 已复制完整内容")
        except Exception as e:
            self.app.update_status(f"✗ 复制失败: {e}")
        self.dismiss()


class ClipboardHistoryTable(DataTable):
    """自定义的历史记录表格"""
    
    BINDINGS = [
        Binding("c", "copy", "复制"),
        Binding("f", "toggle_favorite", "收藏"),
        Binding("delete", "delete_item", "删除"),
        Binding("enter", "copy", "复制"),
        Binding("v", "view_detail", "查看详情"),
        Binding("space", "view_detail", "查看详情", show=False),
    ]
    
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.cursor_type = "row"
        
    def on_mount(self):
        """初始化表格列"""
        self.add_column("⭐", width=3, key="star")
        self.add_column("预览", width=60, key="preview")
        self.add_column("时间", width=12, key="time")
        self.zebra_stripes = True

    def set_preview_column_width(self, width: int):
        """动态调整预览列宽"""
        self.columns["preview"].width = width
    
    def action_copy(self):
        if self.cursor_row is not None:
            self.app.copy_item(self.cursor_row)

    def action_toggle_favorite(self):
        if self.cursor_row is not None:
            self.app.toggle_favorite(self.cursor_row)

    def action_delete_item(self):
        if self.cursor_row is not None:
            self.app.delete_item(self.cursor_row)

    def action_view_detail(self):
        if self.cursor_row is not None:
            self.app.view_detail(self.cursor_row)


class ClipboardManagerApp(App):
    """剪贴板管理器主应用"""
    
    CSS = """
    Screen {
        background: $surface;
    }
    
    #search-container {
        height: 3;
        padding: 0 1;
        background: $boost;
        display: none;
    }
    
    #filter-container {
        height: 3;
        padding: 0 1;
        background: $panel;
    }
    
    #table-container {
        height: 1fr;
        padding: 0 1;
    }
    
    Input {
        width: 100%;
    }
    
    RadioSet {
        width: auto;
        height: auto;
    }
    
    RadioButton {
        width: auto;
        height: auto;
    }
    
    #status-bar {
        height: 1;
        background: $accent;
        color: $text;
        padding: 0 1;
    }
    
    ClipboardHistoryTable {
        height: 100%;
    }
    """
    
    BINDINGS = [
        Binding("q", "quit", "退出"),
        Binding("ctrl+c", "quit", "退出", show=False),
        Binding("/", "focus_search", "搜索"),
        Binding("r", "refresh", "刷新"),
        Binding("v", "view_detail", "查看详情", show=False),
        Binding("ctrl+d", "clear_all", "清空历史"),
        Binding("ctrl+shift+d", "clear_everything", "清空全部", show=False),
        Binding("]", "preview_wider", "预览加宽", show=False),
        Binding("[", "preview_narrower", "预览缩窄", show=False),
        Binding("ctrl+f", "toggle_favorites_filter", "仅收藏", show=False),
        Binding("t", "change_theme", "主题"),
    ]

    TITLE = "剪贴板历史管理器"
    SUB_TITLE = "/ 搜索 | c 复制 | v 详情 | f 收藏 | Del 删除 | t 主题 | Ctrl+F 仅收藏 | Ctrl+D 清空 | q 退出"

    def __init__(self):
        super().__init__()
        self.data_manager = DataManager()
        self.all_items: List[ClipboardItem] = []
        self.displayed_items: List[ClipboardItem] = []
        self.last_clipboard_content = ""
        self.search_query = ""
        self.show_favorites_only = False
        self.preview_width: int = self.data_manager.load_preview_width()
    
    def compose(self) -> ComposeResult:
        """构建界面"""
        yield Header()
        
        # 搜索栏
        with Container(id="search-container"):
            yield Input(placeholder="🔍 搜索剪贴板历史...", id="search-input")
        
        # 过滤栏
        with Horizontal(id="filter-container"):
            yield Label(f"总计: 0 项", id="count-label")
        
        # 历史记录表格
        with Container(id="table-container"):
            yield ClipboardHistoryTable(id="history-table")
        
        # 状态栏
        yield Static("就绪", id="status-bar")
        
        yield Footer()
    
    def on_mount(self):
        """应用启动时"""
        # 加载并应用保存的主题（本次修改，下次直接生效）
        saved_theme = self.data_manager.load_theme()
        if saved_theme and self.get_theme(saved_theme):
            self.theme = saved_theme
        # 加载历史数据
        self.all_items = self.data_manager.load_items()
        # 移除过期项
        self.all_items = [item for item in self.all_items if not item.is_expired()]
        
        # 刷新显示
        self.refresh_display()
        
        # 启动剪贴板监控
        self.start_clipboard_monitoring()
        
        # 获取当前剪贴板内容
        try:
            self.last_clipboard_content = pyperclip.paste()
        except:
            pass

        self.query_one("#history-table", ClipboardHistoryTable).focus()
    
    @work(exclusive=True)
    async def start_clipboard_monitoring(self):
        """Win32 原生事件驱动监控剪贴板，零轮询；每分钟清理过期项"""
        loop = asyncio.get_running_loop()
        clipboard_event = asyncio.Event()

        def _on_change():
            loop.call_soon_threadsafe(clipboard_event.set)

        stop_listener = _start_clipboard_listener(_on_change)
        last_purge = time.monotonic()

        try:
            while True:
                try:
                    # 最多等 60 秒；超时时走过期清理，不处理剪贴板
                    await asyncio.wait_for(clipboard_event.wait(), timeout=60.0)
                    clipboard_event.clear()

                    current_content = pyperclip.paste()
                    if current_content and current_content != self.last_clipboard_content:
                        self.last_clipboard_content = current_content
                        existing = next(
                            (item for item in self.all_items if item.content == current_content),
                            None,
                        )
                        if existing is None:
                            self.add_clipboard_item(ClipboardItem(content=current_content))
                        else:
                            self.move_item_to_front(existing)

                except asyncio.TimeoutError:
                    pass
                except Exception:
                    pass

                if time.monotonic() - last_purge >= 60:
                    last_purge = time.monotonic()
                    self._purge_expired()
        finally:
            stop_listener()

    def _purge_expired(self):
        """清理已过期的非收藏项并刷新显示"""
        before = len(self.all_items)
        self.all_items = [item for item in self.all_items if not item.is_expired()]
        if len(self.all_items) < before:
            self.data_manager.save_items(self.all_items)
            self.refresh_display()
    
    def add_clipboard_item(self, item: ClipboardItem):
        """添加剪贴板项（在主线程中调用）"""
        self.all_items.insert(0, item)
        
        # 限制数量
        if len(self.all_items) > 500:
            self.all_items = self.all_items[:500]
        
        # 保存数据
        self.data_manager.save_items(self.all_items)
        
        # 刷新显示
        self.refresh_display()
        
        # 更新状态
        self.update_status(f"✓ 已添加新项: {item.preview}")

    def move_item_to_front(self, item: ClipboardItem):
        """将已存在的重复项移到列表最前面（在主线程中调用）"""
        if item not in self.all_items:
            return
        self.all_items.remove(item)
        item.timestamp = datetime.now()  # 更新时间为最近复制
        if item.expiry_date:
            item.expiry_date = item.timestamp + timedelta(hours=ClipboardItem.EXPIRY_HOURS)
        self.all_items.insert(0, item)
        self.data_manager.save_items(self.all_items)
        self.refresh_display()
        self.update_status(f"✓ 已置顶: {item.preview}")
    
    def refresh_display(self):
        """刷新显示列表"""
        # 应用过滤
        filtered = self.all_items.copy()
        
        # 收藏过滤
        if self.show_favorites_only:
            filtered = [item for item in filtered if item.is_favorite]
        
        # 搜索过滤
        if self.search_query:
            query = self.search_query.lower()
            filtered = [item for item in filtered if query in item.content.lower()]
        
        # 移除过期项
        filtered = [item for item in filtered if not item.is_expired()]
        
        self.displayed_items = filtered
        
        # 更新表格
        table = self.query_one("#history-table", ClipboardHistoryTable)
        table.set_preview_column_width(self.preview_width)
        table.clear()

        for item in self.displayed_items:
            favorite_icon = "⭐" if item.is_favorite else " "
            preview_text = item.first_line(self.preview_width)
            
            table.add_row(
                favorite_icon,
                preview_text,
                item.time_ago,
            )
        
        # 更新计数和内存
        count_label = self.query_one("#count-label", Label)
        favorite_count = len([item for item in self.all_items if item.is_favorite])
        filter_hint = " [仅收藏]" if self.show_favorites_only else ""
        mem_str = self._get_memory_str()
        count_label.update(f"总计: {len(self.displayed_items)} 项 | 收藏: {favorite_count} 项{filter_hint} | {mem_str}")
    
    def on_input_changed(self, event: Input.Changed):
        """搜索框内容变化"""
        if event.input.id == "search-input":
            self.search_query = event.value
            self.refresh_display()
    
    def action_toggle_favorites_filter(self):
        """切换仅收藏过滤（Ctrl+F）"""
        self.show_favorites_only = not self.show_favorites_only
        self.refresh_display()
        status = "已开启仅收藏" if self.show_favorites_only else "已关闭仅收藏"
        self.update_status(f"✓ {status}")
    
    def copy_item(self, row_index: int):
        if row_index < len(self.displayed_items):
            item = self.displayed_items[row_index]
            try:
                pyperclip.copy(item.content)
                self.update_status(f"✓ 已复制: {item.preview}")
            except Exception as e:
                self.update_status(f"✗ 复制失败: {e}")

    def toggle_favorite(self, row_index: int):
        if row_index < len(self.displayed_items):
            item = self.displayed_items[row_index]
            item.is_favorite = not item.is_favorite
            self.data_manager.save_items(self.all_items)
            self.refresh_display()
            table = self.query_one("#history-table", ClipboardHistoryTable)
            target_row = min(row_index, table.row_count - 1)
            if target_row >= 0:
                table.move_cursor(row=target_row)
            status = "收藏" if item.is_favorite else "取消收藏"
            self.update_status(f"✓ 已{status}: {item.preview}")

    def delete_item(self, row_index: int):
        if row_index < len(self.displayed_items):
            item = self.displayed_items[row_index]
            self.all_items = [i for i in self.all_items if i.id != item.id]
            self.data_manager.save_items(self.all_items)
            self.refresh_display()
            self.update_status(f"✓ 已删除: {item.preview}")

    def view_detail(self, row_index: int):
        if row_index < len(self.displayed_items):
            self.push_screen(DetailViewScreen(self.displayed_items[row_index]))
    
    def action_focus_search(self):
        """呼出搜索框并聚焦"""
        container = self.query_one("#search-container")
        container.display = True
        self.query_one("#search-input", Input).focus()

    def _close_search(self):
        """收起搜索框，清空查询，焦点回到表格"""
        self.query_one("#search-container").display = False
        search_input = self.query_one("#search-input", Input)
        search_input.value = ""
        self.search_query = ""
        self.refresh_display()
        self.query_one("#history-table", ClipboardHistoryTable).focus()

    def on_input_submitted(self, event: Input.Submitted):
        """搜索框按 Enter 确认后收起"""
        if event.input.id == "search-input":
            self._close_search()

    def on_key(self, event) -> None:
        """Escape 收起搜索框"""
        search_container = self.query_one("#search-container")
        if event.key == "escape" and search_container.display:
            self._close_search()
            event.stop()

    def watch_theme(self, theme: str) -> None:
        """主题变化时自动保存，下次启动直接生效"""
        self.data_manager.save_theme(theme)

    def action_preview_wider(self):
        """加宽预览列"""
        new_width = min(
            self.preview_width + 10,
            DataManager.MAX_PREVIEW_WIDTH,
        )
        if new_width != self.preview_width:
            self.preview_width = new_width
            self.data_manager.save_preview_width(new_width)
            self.refresh_display()
            self.update_status(f"预览宽度: {new_width} 字符")

    def action_preview_narrower(self):
        """缩窄预览列"""
        new_width = max(
            self.preview_width - 10,
            DataManager.MIN_PREVIEW_WIDTH,
        )
        if new_width != self.preview_width:
            self.preview_width = new_width
            self.data_manager.save_preview_width(new_width)
            self.refresh_display()
            self.update_status(f"预览宽度: {new_width} 字符")

    def action_refresh(self):
        """刷新显示"""
        self.refresh_display()
        self.update_status("✓ 已刷新")
    
    def action_clear_all(self):
        """清空所有历史（保留收藏项）"""
        # 只保留收藏项
        favorited_items = [item for item in self.all_items if item.is_favorite]
        non_favorited_count = len(self.all_items) - len(favorited_items)
        
        if non_favorited_count == 0:
            self.update_status("⚠️ 没有可清空的项目（收藏项已保留）")
            return
        
        self.all_items = favorited_items
        self.data_manager.save_items(self.all_items)
        self.refresh_display()
        self.update_status(f"✓ 已清空 {non_favorited_count} 项历史记录，保留 {len(favorited_items)} 项收藏")
    
    def action_clear_everything(self):
        """清空所有内容（包括收藏项）"""
        total_count = len(self.all_items)
        if total_count == 0:
            self.update_status("⚠️ 没有可清空的项目")
            return
        
        self.all_items.clear()
        self.data_manager.save_items(self.all_items)
        self.refresh_display()
        self.update_status(f"✓ 已清空所有内容（包括 {total_count} 项）")
    
    def _get_memory_str(self) -> str:
        """获取当前进程内存占用字符串"""
        if not _HAS_PSUTIL:
            return "内存: N/A"
        try:
            rss = psutil.Process().memory_info().rss
            mb = rss / (1024 * 1024)
            return f"内存: {mb:.1f} MB"
        except Exception:
            return "内存: N/A"

    def update_status(self, message: str):
        """更新状态栏"""
        status_bar = self.query_one("#status-bar", Static)
        status_bar.update(message)


def main():
    """主函数"""
    app = ClipboardManagerApp()
    try:
        app.run()
    except KeyboardInterrupt:
        pass


if __name__ == "__main__":
    main()
