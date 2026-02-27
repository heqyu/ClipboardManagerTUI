# 安装和使用指南

## 📦 安装步骤

### 方法 1: 使用 pip（推荐）

```bash
# 1. 进入项目目录
cd ClipboardManagerTUI

# 2. 安装依赖
pip install -r requirements.txt

# 3. 运行程序
python clipboard_manager.py
```

### 方法 2: 使用虚拟环境（推荐用于开发）

```bash
# 1. 创建虚拟环境
python -m venv venv

# 2. 激活虚拟环境
# Linux/macOS:
source venv/bin/activate
# Windows:
venv\Scripts\activate

# 3. 安装依赖
pip install -r requirements.txt

# 4. 运行程序
python clipboard_manager.py
```

### 方法 3: 创建可执行文件（Linux/macOS）

```bash
# 1. 添加执行权限
chmod +x clipboard_manager.py

# 2. 直接运行
./clipboard_manager.py
```

## 🎮 基础使用教程

### 第一次启动

1. **启动程序**
   ```bash
   python clipboard_manager.py
   ```

2. **界面概览**
   - 顶部：标题栏和状态信息
   - 第二行：搜索输入框
   - 第三行：过滤选项和计数
   - 主体：历史记录表格
   - 底部：快捷键提示

3. **测试功能**
   - 复制一些文本（Ctrl+C）
   - 观察程序自动添加到列表
   - 使用方向键选择项目
   - 按 `c` 复制回剪贴板

### 常用操作流程

#### 场景 1: 查找历史内容

```
1. 按 / 键聚焦搜索框
2. 输入关键词（如 "密码"）
3. 查看过滤后的结果
4. 使用 ↑↓ 选择需要的项
5. 按 c 或 Enter 复制
```

#### 场景 2: 管理收藏项

```
1. 使用 ↑↓ 选择重要内容
2. 按 f 键收藏
3. 勾选"仅收藏"查看所有收藏
4. 再次按 f 取消收藏
```

#### 场景 3: 清理历史

```
# 删除单个项目
1. 选择要删除的项
2. 按 Delete 键

# 清空所有历史
1. 按 Ctrl+D
2. 确认清空
```

## ⚙️ 系统特定配置

### Linux

#### Ubuntu/Debian
```bash
# 安装剪贴板依赖
sudo apt update
sudo apt install xclip python3-pip

# 安装 Python 包
pip3 install textual pyperclip
```

#### Fedora/RHEL/CentOS
```bash
# 安装依赖
sudo dnf install xclip python3-pip

# 安装 Python 包
pip3 install textual pyperclip
```

#### Arch Linux
```bash
# 安装依赖
sudo pacman -S xclip python-pip

# 安装 Python 包
pip install textual pyperclip
```

### macOS

```bash
# 使用 Homebrew 安装 Python（如果还没有）
brew install python3

# 安装依赖
pip3 install textual pyperclip
```

### Windows

```bash
# 使用 PowerShell 或 CMD
pip install textual pyperclip

# 运行程序
python clipboard_manager.py
```

**推荐终端**: Windows Terminal (从 Microsoft Store 安装)

## 🎨 终端推荐

为了获得最佳体验，推荐使用以下终端：

### Linux
- **GNOME Terminal** (默认)
- **Konsole** (KDE 默认)
- **Alacritty** (高性能)
- **Kitty** (功能丰富)

### macOS
- **iTerm2** (推荐)
- **Terminal.app** (系统自带)
- **Alacritty**

### Windows
- **Windows Terminal** (强烈推荐)
- **ConEmu**
- **Cmder**

## 🔧 配置终端

### 设置 UTF-8 编码

**Linux/macOS** (在 `~/.bashrc` 或 `~/.zshrc` 中添加):
```bash
export LANG=zh_CN.UTF-8
export LC_ALL=zh_CN.UTF-8
```

**Windows** (PowerShell):
```powershell
[Console]::OutputEncoding = [System.Text.Encoding]::UTF8
```

### 启用 256 色支持

```bash
export TERM=xterm-256color
```

### 调整终端大小

推荐最小尺寸：
- 宽度: 80 列
- 高度: 24 行

最佳体验：
- 宽度: 100+ 列
- 高度: 30+ 行

## 🚀 性能优化

### 1. 减少监控频率（降低 CPU 使用）

编辑 `clipboard_manager.py`，找到：
```python
time.sleep(1)  # 改为 2 或更大
```

### 2. 限制历史记录数量

```python
if len(self.all_items) > 500:  # 改为 100 或更小
```

### 3. 禁用自动保存（手动保存）

注释掉自动保存代码，添加手动保存快捷键。

## 🐛 故障排除

### 问题 1: 剪贴板不工作

**症状**: 复制内容后程序没有反应

**Linux 解决方案**:
```bash
# 检查是否安装了 xclip 或 xsel
which xclip
which xsel

# 如果都没有，安装一个
sudo apt install xclip
```

**测试剪贴板**:
```python
import pyperclip
pyperclip.copy("test")
print(pyperclip.paste())  # 应该输出 "test"
```

### 问题 2: 中文显示乱码

**解决方案**:
```bash
# 检查系统 locale
locale

# 安装中文语言包（Ubuntu/Debian）
sudo apt install language-pack-zh-hans

# 设置环境变量
export LANG=zh_CN.UTF-8
export LC_ALL=zh_CN.UTF-8
```

### 问题 3: 程序启动报错

**ModuleNotFoundError: No module named 'textual'**
```bash
pip install textual pyperclip
```

**Permission denied**
```bash
chmod +x clipboard_manager.py
```

### 问题 4: 终端显示问题

**颜色不正常**:
```bash
export TERM=xterm-256color
```

**界面错乱**:
- 调整终端窗口大小
- 按 `r` 刷新界面
- 重启程序

## 📊 使用技巧

### 技巧 1: 快速访问收藏

```
1. 复制常用内容（如邮箱、地址）
2. 按 f 收藏
3. 下次使用时勾选"仅收藏"
4. 快速找到并复制
```

### 技巧 2: 批量管理

```
1. 使用搜索功能过滤
2. 逐个查看和删除不需要的项
3. 保留重要内容并收藏
```

### 技巧 3: 工作流集成

```bash
# 创建别名（在 ~/.bashrc 中）
alias cb='python /path/to/clipboard_manager.py'

# 使用
cb  # 快速启动
```

### 技巧 4: 定期备份

```bash
# 备份历史记录
cp ~/.clipboard_manager/history.json ~/backup/

# 恢复历史记录
cp ~/backup/history.json ~/.clipboard_manager/
```

## 🎯 进阶使用

### 自定义样式

编辑程序中的 CSS：
```python
CSS = """
Screen {
    background: $surface;  # 修改背景色
}
"""
```

### 添加新功能

程序采用模块化设计，可以轻松扩展：
- 修改 `ClipboardItem` 类添加新属性
- 添加新的快捷键绑定
- 自定义过滤逻辑

## 📞 获取帮助

如果遇到问题：

1. 查看 README.md 文档
2. 检查终端输出的错误信息
3. 确认依赖已正确安装
4. 尝试在虚拟环境中运行

## ✅ 快速检查清单

- [ ] Python 3.8+ 已安装
- [ ] pip 可用
- [ ] textual 和 pyperclip 已安装
- [ ] 终端支持 UTF-8 和颜色
- [ ] Linux 用户已安装 xclip/xsel
- [ ] 剪贴板功能正常

全部打勾后应该可以正常使用了！
