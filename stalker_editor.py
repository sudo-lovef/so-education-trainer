#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Stalker Online - Unified Editor
- Inventory Editor (decompiles Avatar.pyc, edits spawn items, compiles back)
- Player Spawn Editor (interactive map, edits playersdata.json)
All working files stored locally. Game folder path configurable.
"""

import os
import re
import shutil
import subprocess
import sys
import json
import tkinter as tk
from tkinter import ttk, messagebox, filedialog
from urllib.request import urlretrieve
import zipfile
from PIL import Image, ImageTk

try:
    import uncompyle6
    from uncompyle6 import main as uncompyle6_main
    UNCOMPYLE6_AVAILABLE = True
except ImportError:
    UNCOMPYLE6_AVAILABLE = False


class StalkerEditor:
    def __init__(self, root):
        self.root = root
        self.root.title("Stalker Online - Unified Editor")
        self.root.geometry("1200x800")
        
        # App folder (where this script lives)
        self.app_dir = os.path.dirname(os.path.abspath(__file__))
        self.work_dir = os.path.join(self.app_dir, "stalker_editor_work")
        self.decompiled_dir = os.path.join(self.work_dir, "decompiled")
        self.portable_py26_dir = os.path.join(self.decompiled_dir, "portable_python26")
        self.portable_py26_exe = os.path.join(self.portable_py26_dir, "python.exe")
        self.portable_py26_url = "https://github.com/FuturisticGoo/portable_python/raw/main/py_distros/python_2.6_wpsw_wu6.zip"
        self.portable_py26_zip = os.path.join(self.decompiled_dir, "python26_portable.zip")
        
        # Config file for remembering game folder
        self.config_file = os.path.join(self.app_dir, "stalker_editor_config.json")
        
        # Game paths (user configurable)
        self.game_root = None
        self.avatar_pyc = None
        self.items_pyc = None
        self.players_data_file = None
        self.maps_dir = None
        
        # Load saved game folder
        self.load_config()
        
        # Data
        self.avatar_source = ""
        self.items_source = ""
        self.spawn_items = []
        self.all_items = {}
        self.players_data = {}
        
        # Spawn editor state
        self.current_map_file = None
        self.map_config = None
        self.map_image = None
        self.map_photo = None
        self.scale = 1.0
        self.selected_player = None
        self.spawn_marker = None
        
        self.setup_ui()
        self.select_game_folder()
    
    def setup_ui(self):
        # Top toolbar
        toolbar = ttk.Frame(self.root, padding=5)
        toolbar.pack(fill=tk.X)
        
        ttk.Button(toolbar, text="📁 Game Folder", command=self.select_game_folder).pack(side=tk.LEFT, padx=5)
        self.folder_label = ttk.Label(toolbar, text="Not selected", foreground="gray")
        self.folder_label.pack(side=tk.LEFT, padx=10)
        
        # Notebook for tabs
        self.notebook = ttk.Notebook(self.root)
        self.notebook.pack(fill=tk.BOTH, expand=True, padx=5, pady=5)
        
        # Tab 1: Inventory Editor
        self.tab_inventory = ttk.Frame(self.notebook)
        self.notebook.add(self.tab_inventory, text="🎒 Inventory Editor")
        self.setup_inventory_tab()
        
        # Tab 2: Spawn Editor (will be set up after game folder selected)
        self.tab_spawn = ttk.Frame(self.notebook)
        self.notebook.add(self.tab_spawn, text="📍 Spawn Editor")
        self.spawn_tab_setup = False
        
        # Status bar
        self.status_var = tk.StringVar(value="Select game folder to begin")
        ttk.Label(self.root, textvariable=self.status_var, relief=tk.SUNKEN, anchor=tk.W).pack(fill=tk.X, side=tk.BOTTOM, padx=5, pady=5)
        
        # Style
        style = ttk.Style()
        style.configure("Accent.TButton", font=("Segoe UI", 10, "bold"))
    
    def load_config(self):
        """Load saved game folder path from config file"""
        try:
            if os.path.exists(self.config_file):
                with open(self.config_file, 'r', encoding='utf-8') as f:
                    config = json.load(f)
                    path = config.get("game_root")
                    if path and os.path.exists(os.path.join(path, "packs")) and os.path.exists(os.path.join(path, "game")):
                        self.game_root = path
                        self.avatar_pyc = os.path.join(path, r"packs\res\scripts\client\Avatar.pyc")
                        self.items_pyc = os.path.join(path, r"packs\res\scripts\common\Items.pyc")
                        self.players_data_file = os.path.join(path, r"game\playersdata.json")
                        self.maps_dir = os.path.join(path, r"packs\res\gui\maps\worldMaps")
        except Exception as e:
            print(f"Config load error: {e}")
    
    def save_config(self):
        """Save game folder path to config file"""
        try:
            config = {"game_root": self.game_root}
            with open(self.config_file, 'w', encoding='utf-8') as f:
                json.dump(config, f, indent=2)
        except Exception as e:
            print(f"Config save error: {e}")
    
    def select_game_folder(self):
        """Let user select the game root folder"""
        initial = self.game_root or os.path.dirname(self.app_dir)
        folder = filedialog.askdirectory(title="Select Stalker Online game folder (contains 'packs' and 'game' folders)", initialdir=initial)
        if not folder:
            if not self.game_root:
                self.root.quit()
            return
        
        # Validate folder structure
        packs = os.path.join(folder, "packs")
        game = os.path.join(folder, "game")
        if not os.path.exists(packs) or not os.path.exists(game):
            messagebox.showerror("Error", "Selected folder must contain 'packs' and 'game' subfolders")
            return
        
        self.game_root = folder
        self.avatar_pyc = os.path.join(folder, r"packs\res\scripts\client\Avatar.pyc")
        self.items_pyc = os.path.join(folder, r"packs\res\scripts\common\Items.pyc")
        self.players_data_file = os.path.join(folder, r"game\playersdata.json")
        self.maps_dir = os.path.join(folder, r"packs\res\gui\maps\worldMaps")
        
        # Verify key files exist
        for f in [self.avatar_pyc, self.items_pyc, self.players_data_file]:
            if not os.path.exists(f):
                messagebox.showwarning("Warning", f"File not found: {f}")
        
        # Save config
        self.save_config()
        
        rel = os.path.relpath(folder, os.path.dirname(folder))
        self.folder_label.config(text=rel, foreground="green")
        self.status_var.set(f"Game folder: {rel}")
        
        # Initialize work directories
        os.makedirs(self.decompiled_dir, exist_ok=True)
        
        # Load data
        self.load_all_data()
        
        # Setup spawn tab now that we have map directory
        if not self.spawn_tab_setup:
            self.setup_spawn_tab()
            self.spawn_tab_setup = True
    
    def load_all_data(self):
        """Load all data on startup / folder change"""
        self.status_var.set("Decompiling Avatar.pyc...")
        self.root.update()
        self.decompile_avatar()
        
        # Items - cached
        items_py = os.path.join(self.decompiled_dir, "Items.py")
        if not os.path.exists(items_py):
            self.status_var.set("Decompiling Items.pyc (first time)...")
            self.root.update()
            self.decompile_items()
        else:
            self.status_var.set("Loading cached Items...")
            self.root.update()
            with open(items_py, 'r', encoding='utf-8') as f:
                self.items_source = f.read()
        
        # Players data
        self.load_players_data()
        
        # Parse
        self.parse_spawn()
        self.parse_all_items()
        self.parse_map_configs()
        
        # Setup UI (inventory tab only, spawn tab set up in select_game_folder)
        self.setup_inventory_tab()
        
        self.status_var.set(f"Ready: {len(self.spawn_items)} spawn items, {len(self.players_data)} players")
    
    # ===== DECOMPILATION =====
    def decompile_avatar(self):
        if not UNCOMPYLE6_AVAILABLE:
            messagebox.showerror("Error", "Need uncompyle6: pip install uncompyle6")
            return
        
        os.makedirs(self.decompiled_dir, exist_ok=True)
        self.status_var.set("Decompiling Avatar.pyc...")
        self.root.update()
        with open(os.path.join(self.decompiled_dir, "Avatar.py"), 'w', encoding='utf-8') as f:
            uncompyle6.main.decompile_file(self.avatar_pyc, f)
        with open(os.path.join(self.decompiled_dir, "Avatar.py"), 'r', encoding='utf-8') as f:
            self.avatar_source = f.read()
    
    def decompile_items(self):
        if not UNCOMPYLE6_AVAILABLE:
            messagebox.showerror("Error", "Need uncompyle6: pip install uncompyle6")
            return
        
        os.makedirs(self.decompiled_dir, exist_ok=True)
        self.status_var.set("Decompiling Items.pyc...")
        self.root.update()
        with open(os.path.join(self.decompiled_dir, "Items.py"), 'w', encoding='utf-8') as f:
            uncompyle6.main.decompile_file(self.items_pyc, f)
        with open(os.path.join(self.decompiled_dir, "Items.py"), 'r', encoding='utf-8') as f:
            self.items_source = f.read()
    
    def ensure_portable_python26(self):
        if os.path.exists(self.portable_py26_exe):
            return True
        
        self.status_var.set("Downloading portable Python 2.6...")
        self.root.update()
        
        os.makedirs(self.decompiled_dir, exist_ok=True)
        
        def progress(block_num, block_size, total_size):
            if total_size > 0:
                percent = min(100, block_num * block_size * 100 // total_size)
                self.status_var.set(f"Downloading Python 2.6: {percent}%")
                self.root.update()
        
        try:
            urlretrieve(self.portable_py26_url, self.portable_py26_zip, progress)
            self.status_var.set("Extracting Python 2.6...")
            self.root.update()
            
            with zipfile.ZipFile(self.portable_py26_zip, 'r') as zf:
                zf.extractall(self.portable_py26_dir)
            
            # Flatten if needed
            for root, dirs, files in os.walk(self.portable_py26_dir):
                if "python.exe" in files and root != self.portable_py26_dir:
                    for item in os.listdir(root):
                        src = os.path.join(root, item)
                        dst = os.path.join(self.portable_py26_dir, item)
                        if os.path.isdir(src):
                            shutil.move(src, dst)
                        else:
                            shutil.move(src, dst)
                    break
            
            if os.path.exists(self.portable_py26_exe):
                self.status_var.set("Portable Python 2.6 ready")
                return True
            else:
                raise Exception("python.exe not found after extraction")
        except Exception as e:
            self.status_var.set(f"Download failed: {e}")
            messagebox.showerror("Error", f"Failed to download portable Python 2.6:\n{e}")
            return False
    
    def find_python26(self):
        # Try portable first
        if os.path.exists(self.portable_py26_exe):
            return self.portable_py26_exe
        
        # System fallback
        paths = [
            r"C:\Python26\python.exe",
            r"C:\Python27\python.exe",
            os.path.join(os.environ.get("LOCALAPPDATA", ""), "Programs\\Python\\Python27\\python.exe"),
            os.path.join(os.environ.get("PROGRAMFILES", ""), "Python27\\python.exe"),
            os.path.join(os.environ.get("PROGRAMFILES(X86)", ""), "Python27\\python.exe"),
            "python2.7", "python2", "python",
        ]
        for p in paths:
            try:
                r = subprocess.run([p, "-c", "import sys; print(sys.version_info[0])"], capture_output=True, text=True, timeout=5)
                if r.returncode == 0 and r.stdout.strip() == "2":
                    return p
            except:
                continue
        return None
    
    # ===== INVENTORY PARSING =====
    def parse_spawn(self):
        self.spawn_items = []
        match = re.search(r'def prerequisites\(self\):.*?(?=\n    def |\nclass |\Z)', self.avatar_source, re.DOTALL)
        if match:
            pattern = r"self\.spawn_new_item\(ItemsCatalog\.(\w+)\['TypeID'\]\)"
            for m in re.findall(pattern, match.group(0)):
                self.spawn_items.append(m)
    
    def parse_all_items(self):
        self.all_items = {}
        categories = ['WEAPONS', 'CLOTHS', 'AMMOS', 'ARTIFACTS', 'GADJETS', 'BUFFS', 'PARTS', 'EXPLOSIONS', 'LOOTS']
        
        for cat in categories:
            start = self.items_source.rfind(cat + ' = {')
            if start >= 0:
                brace = 0
                end = start
                for i, ch in enumerate(self.items_source[start:]):
                    if ch == '{': brace += 1
                    elif ch == '}':
                        brace -= 1
                        if brace == 0:
                            end = start + i + 1
                            break
                if brace == 0:
                    content = self.items_source[start:end]
                    for item in re.findall(r'\(\s*(\w+)\[\'TypeID\'\]\)\s*:\s*\1', content):
                        display = item.replace('_', ' ')
                        if cat not in self.all_items:
                            self.all_items[cat] = []
                        self.all_items[cat].append((item, display))
        
        # Update category combos
        cats = ["All"] + sorted(self.all_items.keys())
        if hasattr(self, 'cat_combo'):
            self.cat_combo['values'] = cats
            self.cat_combo.set("All")
        if hasattr(self, 'cat_combo2'):
            self.cat_combo2['values'] = cats
            self.cat_combo2.set("All")
    
    def parse_map_configs(self):
        # Map configurations loaded in spawn editor setup
        pass
    
    def load_players_data(self):
        try:
            with open(self.players_data_file, 'r', encoding='utf-8') as f:
                self.players_data = json.load(f)
        except Exception as e:
            messagebox.showerror("Error", f"Failed to load playersdata.json: {e}")
            self.players_data = {}
    
    # ===== INVENTORY TAB =====
    def setup_inventory_tab(self):
        # Clear existing
        for widget in self.tab_inventory.winfo_children():
            widget.destroy()
        
        # Top bar
        top = ttk.Frame(self.tab_inventory, padding=10)
        top.pack(fill=tk.X)
        
        ttk.Button(top, text="↻ Reload from Game", command=self.reload_from_game).pack(side=tk.LEFT, padx=5)
        ttk.Button(top, text="💾 Save & Compile", command=self.save_and_compile, style="Accent.TButton").pack(side=tk.LEFT, padx=5)
        ttk.Button(top, text="💾 Backup Avatar.pyc", command=self.backup_avatar).pack(side=tk.LEFT, padx=5)
        
        self.inv_status = ttk.Label(top, text="", foreground="gray")
        self.inv_status.pack(side=tk.LEFT, padx=20)
        
        # Main area
        main = ttk.Frame(self.tab_inventory, padding=10)
        main.pack(fill=tk.BOTH, expand=True)
        
        # LEFT: Current spawn items
        left = ttk.LabelFrame(main, text="Spawn Items (double-click to remove)", padding=5)
        left.pack(side=tk.LEFT, fill=tk.BOTH, expand=True, padx=(0, 5))
        
        self.spawn_list = tk.Listbox(left, font=("Consolas", 10), height=20)
        self.spawn_list.pack(fill=tk.BOTH, expand=True)
        self.spawn_list.bind("<Double-1>", self.remove_spawn_item)
        
        ttk.Label(left, text="Double-click to remove", foreground="gray").pack()
        
        # RIGHT: Add items
        right = ttk.LabelFrame(main, text="Add Items", padding=5)
        right.pack(side=tk.RIGHT, fill=tk.BOTH, expand=True, padx=(5, 0))
        
        # Search
        ttk.Label(right, text="Search:").pack(anchor=tk.W)
        self.search_var = tk.StringVar()
        search_entry = ttk.Entry(right, textvariable=self.search_var, font=("Consolas", 10))
        search_entry.pack(fill=tk.X, pady=(0, 5))
        search_entry.bind("<KeyRelease>", self.filter_items)
        search_entry.bind("<Return>", lambda e: self.add_first())
        search_entry.focus()
        
        # Category filter
        ttk.Label(right, text="Category:").pack(anchor=tk.W)
        self.cat_var = tk.StringVar(value="All")
        self.cat_combo = ttk.Combobox(right, textvariable=self.cat_var, state="readonly")
        self.cat_combo.pack(fill=tk.X, pady=(0, 5))
        self.cat_combo.bind("<<ComboboxSelected>>", self.filter_items)
        
        # Items list
        self.items_list = tk.Listbox(right, font=("Consolas", 10), height=15)
        self.items_list.pack(fill=tk.BOTH, expand=True)
        self.items_list.bind("<Double-1>", self.add_spawn_item)
        
        ttk.Button(right, text="➕ ADD SELECTED", command=self.add_spawn_item, style="Accent.TButton").pack(fill=tk.X, pady=5, ipady=5)
        ttk.Button(right, text="🗑 CLEAR ALL", command=self.clear_all_spawn).pack(fill=tk.X, pady=5, ipady=5)
        
        self.refresh_spawn_list()
        self.filter_items()
    
    def refresh_spawn_list(self):
        self.spawn_list.delete(0, tk.END)
        for i, item in enumerate(self.spawn_items, 1):
            self.spawn_list.insert(tk.END, f"{i:2d}. {item}")
        self.inv_status.config(text=f"{len(self.spawn_items)} items")
    
    def filter_items(self, event=None):
        cat = self.cat_var.get()
        search = self.search_var.get().lower()
        
        self.items_list.delete(0, tk.END)
        
        cats = [cat] if cat != "All" else list(self.all_items.keys())
        count = 0
        for c in cats:
            if c in self.all_items:
                for item_name, display in self.all_items[c]:
                    if search in item_name.lower() or search in display.lower():
                        self.items_list.insert(tk.END, f"[{c}] {display} ({item_name})")
                        count += 1
        
        self.inv_status.config(text=f"Showing {count} items")
    
    def add_spawn_item(self, event=None):
        sel = self.items_list.curselection()
        if not sel:
            return
        text = self.items_list.get(sel[0])
        match = re.search(r'\((\w+)\)$', text)
        if match:
            item_name = match.group(1)
            if item_name not in self.spawn_items:
                self.spawn_items.append(item_name)
                self.refresh_spawn_list()
                self.inv_status.config(text=f"Added: {item_name}")
            else:
                messagebox.showinfo("Already there", f"{item_name} is already in spawn list")
    
    def add_first(self):
        if self.items_list.size() > 0:
            self.items_list.selection_set(0)
            self.add_spawn_item()
    
    def remove_spawn_item(self, event):
        sel = self.spawn_list.curselection()
        if sel:
            idx = sel[0]
            removed = self.spawn_items.pop(idx)
            self.refresh_spawn_list()
            self.inv_status.config(text=f"Removed: {removed}")
    
    def clear_all_spawn(self):
        if messagebox.askyesno("Confirm", "Clear ALL spawn items?"):
            self.spawn_items.clear()
            self.refresh_spawn_list()
            self.inv_status.config(text="Cleared all items")
    
    def reload_from_game(self):
        self.status_var.set("Reloading from game...")
        self.root.update()
        self.decompile_avatar()
        self.parse_spawn()
        self.refresh_spawn_list()
        self.status_var.set(f"Reloaded: {len(self.spawn_items)} spawn items")
    
    def backup_avatar(self):
        backup = self.avatar_pyc + ".backup"
        try:
            shutil.copy2(self.avatar_pyc, backup)
            messagebox.showinfo("Done", f"Backup: {backup}")
        except Exception as e:
            messagebox.showerror("Error", str(e))
    
    def save_and_compile(self):
        if not self.avatar_source or not self.spawn_items:
            messagebox.showerror("Error", "Nothing to save")
            return
        
        # Generate new prerequisites
        lines = [f"        self.spawn_new_item(ItemsCatalog.{item}['TypeID'])" for item in self.spawn_items]
        new_body = "\n".join(lines)
        
        start_marker = "self.item_id = ItemsCatalog.MAX_ITEM_NUMBER + 1"
        end_marker = "player_name = self.name"
        
        start_idx = self.avatar_source.find(start_marker)
        end_idx = self.avatar_source.find(end_marker)
        
        if start_idx == -1 or end_idx == -1:
            messagebox.showerror("Error", "Could not find prerequisites method")
            return
        
        # Find line boundaries
        line_end = self.avatar_source.find('\n', start_idx)
        if line_end == -1:
            line_end = len(self.avatar_source)
        
        line_start = self.avatar_source.rfind('\n', 0, end_idx) + 1
        
        new_source = self.avatar_source[:line_end + 1] + new_body + "\n" + self.avatar_source[line_start:]
        
        # Remove spurious module-level return
        new_source = re.sub(r'\nreturn\s*$', '', new_source)
        
        mod_py = os.path.join(self.decompiled_dir, "Avatar_modified.py")
        with open(mod_py, 'w', encoding='utf-8') as f:
            f.write(new_source)
        
        # Compile
        self.inv_status.config(text="Compiling...", foreground="orange")
        self.root.update()
        
        py26 = self.find_python26()
        if not py26:
            if self.ensure_portable_python26():
                py26 = self.portable_py26_exe
        
        if not py26:
            messagebox.showerror("Error", "Python 2.6/2.7 not found. Install Python 2.7 or use portable download.")
            return
        
        self.inv_status.config(text=f"Compiling with {os.path.basename(py26)}...", foreground="orange")
        self.root.update()
        
        try:
            r = subprocess.run([py26, "-m", "py_compile", mod_py], capture_output=True, text=True, timeout=60)
            if r.returncode != 0:
                raise Exception(r.stderr)
            
            # Find .pyc
            mod_pyc = mod_py + "c"
            if not os.path.exists(mod_pyc):
                for root, dirs, files in os.walk(os.path.join(self.decompiled_dir, "__pycache__")):
                    for f in files:
                        if f.startswith("Avatar_modified") and f.endswith(".pyc"):
                            mod_pyc = os.path.join(root, f)
                            break
            
            if not os.path.exists(mod_pyc):
                raise Exception("Compiled .pyc not found")
            
            # Backup and replace
            shutil.copy2(self.avatar_pyc, self.avatar_pyc + ".backup")
            shutil.copy2(mod_pyc, self.avatar_pyc)
            
            messagebox.showinfo("Success!", f"Compiled and replaced:\n{self.avatar_pyc}\nBackup created")
            self.inv_status.config(text="Compiled & replaced!", foreground="green")
            
            # Reload to verify
            self.decompile_avatar()
            self.parse_spawn()
            self.refresh_spawn_list()
            
        except Exception as e:
            messagebox.showerror("Compile Failed", f"Error: {e}")
            self.inv_status.config(text="Compile failed", foreground="red")
    
    # ===== SPAWN EDITOR TAB =====
    MAP_CONFIGS = {
        # OUTLANDS & MAIN MAPS
        "minimap_outlands.dds": {
            "name": "Outlands (Main)", "spaces": ["spaces/outlands"],
            "world_bounds": {"x_min": -2000, "x_max": 2000, "z_min": -2000, "z_max": 2000},
            "prefer_dds": True, "flip_image": True,
        },
        "minimap_outlands_airport.dds": {
            "name": "Outlands Airport", "spaces": ["spaces/outlands_airport"],
            "world_bounds": {"x_min": -1000, "x_max": 1000, "z_min": -1000, "z_max": 1000},
            "prefer_dds": True, "flip_image": True,
        },
        "minimap_outlands_caravan.dds": {
            "name": "Outlands Caravan", "spaces": ["spaces/outlands_caravan"],
            "world_bounds": {"x_min": -2000, "x_max": 2000, "z_min": -2000, "z_max": 2000},
            "prefer_dds": True, "flip_image": True,
        },
        "map_mainspace.jpg": {
            "name": "Main Space (All Outlands)", "spaces": ["spaces/outlands", "spaces/outlands_airport", "spaces/outlands_caravan"],
            "world_bounds": {"x_min": -2000, "x_max": 2000, "z_min": -2000, "z_max": 2000},
            "prefer_dds": False, "flip_image": True,
        },
        # CITIES & TOWNS
        "worldMap_liubich1.dds": {
            "name": "City Lubech", "spaces": ["spaces/city_lubech"],
            "world_bounds": {"x_min": -2000, "x_max": 2000, "z_min": -2000, "z_max": 2000},
            "prefer_dds": True, "flip_image": False,
        },
        "minimap_noob_city.jpg": {
            "name": "Noob City", "spaces": ["spaces/noob_city"],
            "world_bounds": {"x_min": -2000, "x_max": 2000, "z_min": -2000, "z_max": 2000},
            "prefer_dds": False, "flip_image": True,
        },
        "worldMap_novaya.dds": {
            "name": "Novaya", "spaces": ["spaces/novaya"],
            "world_bounds": {"x_min": -2000, "x_max": 2000, "z_min": -2000, "z_max": 2000},
            "prefer_dds": True, "flip_image": False,
        },
        "WorldMapSO.dds": {
            "name": "SO Origins", "spaces": ["spaces/so_origins"],
            "world_bounds": {"x_min": -1000, "x_max": 1000, "z_min": -1000, "z_max": 1000},
            "prefer_dds": True, "flip_image": False,
        },
        # OTHER LOCATIONS
        "minimap_volkano.jpg": {
            "name": "Volkano / Volcano", "spaces": ["spaces/volkano", "spaces/volcano"],
            "world_bounds": {"x_min": -1000, "x_max": 1000, "z_min": -1000, "z_max": 1000},
            "prefer_dds": False, "flip_image": True,
        },
        "minimap_vesuvius.jpg": {
            "name": "Vesuvius", "spaces": ["spaces/vesuvius"],
            "world_bounds": {"x_min": -1000, "x_max": 1000, "z_min": -1000, "z_max": 1000},
            "prefer_dds": False, "flip_image": True,
        },
        "minimap_tunguska.jpg": {
            "name": "Tunguska", "spaces": ["spaces/tunguska"],
            "world_bounds": {"x_min": -1000, "x_max": 1000, "z_min": -1000, "z_max": 1000},
            "prefer_dds": False, "flip_image": True,
        },
        "minimap_steppe.jpg": {
            "name": "Steppe", "spaces": ["spaces/steppe", "spaces/steppe_dust"],
            "world_bounds": {"x_min": -2000, "x_max": 2000, "z_min": -2000, "z_max": 2000},
            "prefer_dds": False, "flip_image": True,
        },
        "minimap_steppe_dust.jpg": {
            "name": "Steppe Dust", "spaces": ["spaces/steppe_dust"],
            "world_bounds": {"x_min": -2000, "x_max": 2000, "z_min": -2000, "z_max": 2000},
            "prefer_dds": False, "flip_image": True,
        },
        "minimap_swamp.dds": {
            "name": "Swamp / Zoo", "spaces": ["spaces/swamp", "spaces/zoo", "spaces/zoo2"],
            "world_bounds": {"x_min": -2000, "x_max": 2000, "z_min": -2000, "z_max": 2000},
            "prefer_dds": True, "flip_image": True,
        },
        "minimap_prison01.dds": {
            "name": "Prison 01", "spaces": ["spaces/prison01", "spaces/pk_prison01"],
            "world_bounds": {"x_min": -500, "x_max": 500, "z_min": -500, "z_max": 500},
            "prefer_dds": True, "flip_image": False,
        },
        "minimap_pk_prison01.dds": {
            "name": "PK Prison 01", "spaces": ["spaces/pk_prison01"],
            "world_bounds": {"x_min": -500, "x_max": 500, "z_min": -500, "z_max": 500},
            "prefer_dds": True, "flip_image": False,
        },
        # DEATHMATCH
        "minimap_dm_snowland.dds": {
            "name": "DM Snowland", "spaces": ["spaces/dm_snowland"],
            "world_bounds": {"x_min": -2000, "x_max": 2000, "z_min": -2000, "z_max": 2000},
            "prefer_dds": True, "flip_image": True,
        },
        "minimap_dm_ryabinushka.dds": {
            "name": "DM Ryabinushka", "spaces": ["spaces/dm_ryabinushka"],
            "world_bounds": {"x_min": -2000, "x_max": 2000, "z_min": -2000, "z_max": 2000},
            "prefer_dds": True, "flip_image": True,
        },
        "minimap_dm_rocks.dds": {
            "name": "DM Rocks", "spaces": ["spaces/dm_rocks"],
            "world_bounds": {"x_min": -2000, "x_max": 2000, "z_min": -2000, "z_max": 2000},
            "prefer_dds": True, "flip_image": True,
        },
        "minimap_dm_outlands_village.dds": {
            "name": "DM Outlands Village", "spaces": ["spaces/dm_outlands_village"],
            "world_bounds": {"x_min": -2000, "x_max": 2000, "z_min": -2000, "z_max": 2000},
            "prefer_dds": True, "flip_image": True,
        },
    }
    
    def setup_spawn_tab(self):
        # Clear existing
        for widget in self.tab_spawn.winfo_children():
            widget.destroy()
        
        # Top toolbar
        toolbar = ttk.Frame(self.tab_spawn, padding=5)
        toolbar.pack(fill=tk.X)
        
        ttk.Label(toolbar, text="Map:").pack(side=tk.LEFT, padx=(0, 5))
        self.map_var = tk.StringVar()
        self.map_combo = ttk.Combobox(toolbar, textvariable=self.map_var, state="readonly", width=35)
        self.map_combo.pack(side=tk.LEFT, padx=5)
        self.map_combo.bind("<<ComboboxSelected>>", self.on_map_change)
        
        ttk.Button(toolbar, text="💾 Save Players Data", command=self.save_players_data).pack(side=tk.LEFT, padx=10)
        ttk.Button(toolbar, text="💾 Backup playersdata.json", command=self.backup_players_data).pack(side=tk.LEFT, padx=5)
        
        self.spawn_status = ttk.Label(toolbar, text="", foreground="gray")
        self.spawn_status.pack(side=tk.LEFT, padx=20)
        
        # Main area
        main = ttk.Frame(self.tab_spawn, padding=5)
        main.pack(fill=tk.BOTH, expand=True)
        
        # LEFT: Players list
        left = ttk.LabelFrame(main, text="Players", padding=5)
        left.pack(side=tk.LEFT, fill=tk.Y, padx=(0, 5))
        left.configure(width=300)
        
        self.players_list = tk.Listbox(left, font=("Consolas", 10), width=35, height=25)
        self.players_list.pack(fill=tk.Y, expand=True)
        self.players_list.bind("<<ListboxSelect>>", self.on_player_select)
        
        btn_frame = ttk.Frame(left)
        btn_frame.pack(fill=tk.X, pady=5)
        ttk.Button(btn_frame, text="Add Player", command=self.add_player).pack(side=tk.LEFT, padx=2, fill=tk.X, expand=True)
        ttk.Button(btn_frame, text="Delete", command=self.delete_player).pack(side=tk.LEFT, padx=2, fill=tk.X, expand=True)
        ttk.Button(btn_frame, text="Duplicate", command=self.duplicate_player).pack(side=tk.LEFT, padx=2, fill=tk.X, expand=True)
        
        # RIGHT: Map view
        right = ttk.Frame(main)
        right.pack(side=tk.RIGHT, fill=tk.BOTH, expand=True)
        
        canvas_frame = ttk.Frame(right)
        canvas_frame.pack(fill=tk.BOTH, expand=True)
        
        self.canvas = tk.Canvas(canvas_frame, bg="gray", cursor="crosshair")
        self.canvas.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)
        
        v_scroll = ttk.Scrollbar(canvas_frame, orient=tk.VERTICAL, command=self.canvas.yview)
        v_scroll.pack(side=tk.RIGHT, fill=tk.Y)
        h_scroll = ttk.Scrollbar(right, orient=tk.HORIZONTAL, command=self.canvas.xview)
        h_scroll.pack(side=tk.BOTTOM, fill=tk.X)
        
        self.canvas.configure(yscrollcommand=v_scroll.set, xscrollcommand=h_scroll.set)
        self.canvas.bind("<Button-1>", self.on_map_click)
        self.canvas.bind("<Motion>", self.on_map_motion)
        
        # Bottom info panel
        bottom = ttk.LabelFrame(right, text="Position & Player Details", padding=5)
        bottom.pack(fill=tk.X, pady=(5, 0))
        
        info = ttk.Frame(bottom)
        info.pack(fill=tk.X)
        
        row0 = ttk.Frame(info)
        row0.pack(fill=tk.X, pady=2)
        ttk.Label(row0, text="Map Pos:").pack(side=tk.LEFT, padx=5)
        self.map_pos_var = tk.StringVar(value="(0, 0)")
        ttk.Label(row0, textvariable=self.map_pos_var, font=("Consolas", 10)).pack(side=tk.LEFT, padx=5)
        
        ttk.Label(row0, text="World Pos:").pack(side=tk.LEFT, padx=15)
        self.world_pos_var = tk.StringVar(value="(0, 0, 0)")
        ttk.Label(row0, textvariable=self.world_pos_var, font=("Consolas", 10)).pack(side=tk.LEFT, padx=5)
        
        row1 = ttk.Frame(info)
        row1.pack(fill=tk.X, pady=5)
        ttk.Label(row1, text="Height (Y):").pack(side=tk.LEFT, padx=5)
        self.height_var = tk.DoubleVar(value=50.0)
        height_spin = ttk.Spinbox(row1, from_=-100, to=500, increment=1, textvariable=self.height_var, width=10)
        height_spin.pack(side=tk.LEFT, padx=5)
        height_spin.bind("<KeyRelease>", self.on_height_change)
        
        ttk.Label(row1, text="Player:").pack(side=tk.LEFT, padx=15)
        self.player_name_var = tk.StringVar(value="")
        ttk.Label(row1, textvariable=self.player_name_var, font=("Consolas", 10, "bold")).pack(side=tk.LEFT, padx=5)
        
        ttk.Label(row1, text="Space:").pack(side=tk.LEFT, padx=15)
        self.space_var = tk.StringVar(value="")
        self.space_combo = ttk.Combobox(row1, textvariable=self.space_var, state="readonly", width=25)
        self.space_combo.pack(side=tk.LEFT, padx=5)
        
        ttk.Button(info, text="Apply Position to Player", command=self.apply_position, style="Accent.TButton").pack(pady=10)
        
        # Initialize
        self.refresh_players_list()
        self.load_map_list()
    
    def load_map_list(self):
        items = []
        for f, cfg in self.MAP_CONFIGS.items():
            path_jpg = os.path.join(self.maps_dir, f)
            path_dds = os.path.join(self.maps_dir, f.replace('.jpg', '.dds'))
            
            if cfg.get("prefer_dds", False):
                if os.path.exists(path_dds):
                    items.append(f"{cfg['name']} ({f.replace('.jpg', '.dds')})")
                elif os.path.exists(path_jpg):
                    items.append(f"{cfg['name']} ({f})")
            else:
                if os.path.exists(path_jpg):
                    items.append(f"{cfg['name']} ({f})")
                elif os.path.exists(path_dds):
                    items.append(f"{cfg['name']} ({f.replace('.jpg', '.dds')})")
        
        self.map_combo['values'] = items
        if items:
            self.map_combo.current(0)
            self.on_map_change()
    
    def on_map_change(self, event=None):
        selection = self.map_combo.current()
        if selection < 0:
            return
        
        display_text = self.map_combo.get()
        import re
        matches = re.findall(r'\(([^)]+)\)', display_text)
        if matches:
            map_file = matches[-1]
        else:
            map_file = list(self.MAP_CONFIGS.keys())[selection]
        
        cfg = None
        for f, c in self.MAP_CONFIGS.items():
            if f == map_file or f.replace('.jpg', '.dds') == map_file or f.replace('.dds', '.jpg') == map_file:
                cfg = c
                break
        
        if not cfg:
            return
        
        # Determine file path
        path_jpg = os.path.join(self.maps_dir, map_file)
        path_dds = os.path.join(self.maps_dir, map_file.replace('.jpg', '.dds').replace('.dds', '.jpg'))
        
        if cfg.get("prefer_dds", False):
            if os.path.exists(path_dds):
                path = path_dds
            elif os.path.exists(path_jpg):
                path = path_jpg
            else:
                return
        else:
            if os.path.exists(path_jpg):
                path = path_jpg
            elif os.path.exists(path_dds):
                path = path_dds
            else:
                return
        
        self.current_map_file = map_file
        self.map_config = cfg
        
        try:
            self.map_image = Image.open(path)
        except Exception as e:
            messagebox.showerror("Error", f"Failed to load image: {e}")
            return
        
        # Flip if needed
        if cfg.get("flip_image", False):
            self.map_image = self.map_image.transpose(Image.FLIP_TOP_BOTTOM)
        
        self.update_map_display()
        
        spaces = cfg.get("spaces", [])
        self.space_combo['values'] = spaces
        if spaces:
            self.space_combo.current(0)
        
        self.spawn_status.config(text=f"Loaded: {cfg['name']} - {self.map_image.size[0]}x{self.map_image.size[1]}")
    
    def update_map_display(self):
        if not self.map_image:
            return
        
        self.canvas.update_idletasks()
        cw = self.canvas.winfo_width()
        ch = self.canvas.winfo_height()
        if cw < 50 or ch < 50:
            cw, ch = 800, 600
        
        iw, ih = self.map_image.size
        scale_x = cw / iw
        scale_y = ch / ih
        self.scale = min(scale_x, scale_y, 2.0)
        
        new_w = int(iw * self.scale)
        new_h = int(ih * self.scale)
        display_img = self.map_image.resize((new_w, new_h), Image.Resampling.LANCZOS)
        
        self.map_photo = ImageTk.PhotoImage(display_img)
        
        self.canvas.delete("all")
        self.canvas.create_image(0, 0, anchor=tk.NW, image=self.map_photo)
        self.canvas.config(scrollregion=(0, 0, new_w, new_h))
        
        if self.spawn_marker and self.selected_player:
            self.draw_spawn_marker()
    
    def on_map_click(self, event):
        if not self.map_config or not self.selected_player:
            return
        
        cx = self.canvas.canvasx(event.x)
        cy = self.canvas.canvasy(event.y)
        
        ix = cx / self.scale
        iy = cy / self.scale
        
        iw, ih = self.map_image.size
        ix = max(0, min(iw - 1, ix))
        iy = max(0, min(ih - 1, iy))
        
        wx, wz = self.image_to_world(ix, iy)
        wy = self.height_var.get()
        
        self.map_pos_var.set(f"({int(ix)}, {int(iy)})")
        self.world_pos_var.set(f"({wx:.1f}, {wy:.1f}, {wz:.1f})")
        
        if self.selected_player:
            self.players_data[self.selected_player]["position"] = [wx, wy, wz]
            self.players_data[self.selected_player]["space_name"] = self.space_var.get()
            self.draw_spawn_marker()
    
    def on_map_motion(self, event):
        if not self.map_config:
            return
        
        cx = self.canvas.canvasx(event.x)
        cy = self.canvas.canvasy(event.y)
        
        ix = cx / self.scale
        iy = cy / self.scale
        
        iw, ih = self.map_image.size
        if 0 <= ix < iw and 0 <= iy < ih:
            wx, wz = self.image_to_world(ix, iy)
            self.map_pos_var.set(f"({int(ix)}, {int(iy)})")
            self.world_pos_var.set(f"({wx:.1f}, {self.height_var.get():.1f}, {wz:.1f})")
    
    def image_to_world(self, ix, iy):
        cfg = self.map_config
        iw, ih = self.map_image.size
        bounds = cfg.get("world_bounds")
        
        if not bounds:
            return 0, 0
        
        nx = ix / iw
        ny = iy / ih
        
        world_x = bounds["x_min"] + nx * (bounds["x_max"] - bounds["x_min"])
        world_z = bounds["z_max"] - ny * (bounds["z_max"] - bounds["z_min"])
        
        return world_x, world_z
    
    def world_to_image(self, wx, wz):
        cfg = self.map_config
        iw, ih = self.map_image.size
        bounds = cfg.get("world_bounds")
        
        if not bounds:
            return 0, 0
        
        nx = (wx - bounds["x_min"]) / (bounds["x_max"] - bounds["x_min"])
        ny = (bounds["z_max"] - wz) / (bounds["z_max"] - bounds["z_min"])
        
        ix = nx * iw
        iy = ny * ih
        
        return ix, iy
    
    def draw_spawn_marker(self):
        self.canvas.delete("spawn_marker")
        
        if not self.selected_player or self.selected_player not in self.players_data:
            return
        
        player = self.players_data[self.selected_player]
        pos = player.get("position", [0, 0, 0])
        wx, wy, wz = pos[0], pos[1], pos[2]
        
        ix, iy = self.world_to_image(wx, wz)
        cx = ix * self.scale
        cy = iy * self.scale
        
        size = 15
        color = "red"
        self.canvas.create_line(cx-size, cy, cx+size, cy, fill=color, width=2, tags="spawn_marker")
        self.canvas.create_line(cx, cy-size, cx, cy+size, fill=color, width=2, tags="spawn_marker")
        self.canvas.create_oval(cx-8, cy-8, cx+8, cy+8, outline=color, width=2, tags="spawn_marker")
        self.canvas.create_text(cx, cy-size-15, text=self.selected_player, fill=color, font=("Arial", 9, "bold"), tags="spawn_marker")
    
    def on_height_change(self, event=None):
        if self.selected_player and self.selected_player in self.players_data:
            pos = self.players_data[self.selected_player].get("position", [0, 0, 0])
            pos[1] = self.height_var.get()
            self.draw_spawn_marker()
    
    def refresh_players_list(self):
        self.players_list.delete(0, tk.END)
        for name in sorted(self.players_data.keys()):
            p = self.players_data[name]
            pos = p.get("position", [0,0,0])
            space = p.get("space_name", "unknown")
            self.players_list.insert(tk.END, f"{name}  [{space}]  ({pos[0]:.0f}, {pos[1]:.0f}, {pos[2]:.0f})")
    
    def on_player_select(self, event):
        sel = self.players_list.curselection()
        if not sel:
            return
        
        text = self.players_list.get(sel[0])
        name = text.split("  ")[0]
        self.selected_player = name
        
        player = self.players_data[name]
        pos = player.get("position", [0, 0, 0])
        space = player.get("space_name", "")
        
        self.player_name_var.set(name)
        self.height_var.set(pos[1])
        self.space_var.set(space)
        self.world_pos_var.set(f"({pos[0]:.1f}, {pos[1]:.1f}, {pos[2]:.1f})")
        
        self.draw_spawn_marker()
        
        if space in self.map_config.get("spaces", []):
            self.center_on_player()
    
    def center_on_player(self):
        if not self.selected_player or not self.map_config:
            return
        
        player = self.players_data[self.selected_player]
        pos = player.get("position", [0, 0, 0])
        wx, wz = pos[0], pos[2]
        
        ix, iy = self.world_to_image(wx, wz)
        cx = ix * self.scale
        cy = iy * self.scale
        
        self.canvas.xview_moveto(max(0, (cx - self.canvas.winfo_width()/2) / self.canvas.winfo_width()))
        self.canvas.yview_moveto(max(0, (cy - self.canvas.winfo_height()/2) / self.canvas.winfo_height()))
    
    def apply_position(self):
        if not self.selected_player:
            messagebox.showwarning("Warning", "No player selected")
            return
        
        player = self.players_data[self.selected_player]
        pos = player.get("position", [0, 0, 0])
        space = self.space_var.get()
        player["space_name"] = space
        
        self.refresh_players_list()
        self.spawn_status.config(text=f"Applied: {self.selected_player} -> ({pos[0]:.1f}, {pos[1]:.1f}, {pos[2]:.1f}) in {space}")
    
    def add_player(self):
        name = tk.simpledialog.askstring("Add Player", "Enter player name:")
        if not name:
            return
        if name in self.players_data:
            messagebox.showwarning("Warning", "Player already exists")
            return
        
        if self.map_config:
            wx = self.map_config["world_bounds"]["x_min"] + self.map_config["world_bounds"]["x_max"] / 2
            wz = self.map_config["world_bounds"]["z_max"] - self.map_config["world_bounds"]["z_min"] / 2
        else:
            wx, wz = 0, 0
        
        self.players_data[name] = {
            "position": [wx, 50.0, wz],
            "direction": [0, 0, 1],
            "yaw": 0,
            "pitch": 0,
            "space_name": self.space_var.get() or (self.map_config["spaces"][0] if self.map_config else "spaces/outlands"),
            "ActiveItemID": 0, "ActiveItemType": 0,
            "ActiveWeaponSet": {"PrimarySlotID": 0, "PrimarySlotType": 0, "PrimarySlotTintID": 0,
                                "SecondarySlotID": 0, "SecondarySlotType": 0, "SecondarySlotTintID": 0,
                                "MeleeSlotID": 0, "MeleeSlotType": 0, "MeleeSlotTintID": 0},
            "ActiveArmorSet": {"HeadID": 0, "HeadType": 0, "MaskID": 0, "MaskType": 0,
                               "ArmorID": 0, "ArmorType": 0, "ShirtID": 0, "ShirtType": 0,
                               "PantsID": 0, "PantsType": 0, "BootsID": 0, "BootsType": 0,
                               "HandsID": 0, "HandsType": 0, "BackPackID": 0, "BackPackType": 0,
                               "HatID": 0, "HatType": 0},
            "PrimaryWeaponUpgrades": {"ScopeType": 0, "SilencerType": 0, "MagazineType": 0, "LightType": 0, "BayonetType": 0, "LauncherType": 0, "ButtType": 0, "AmmoType": 0},
            "SecondaryWeaponUpgrades": {"ScopeType": 0, "SilencerType": 0, "MagazineType": 0, "LightType": 0, "BayonetType": 0, "LauncherType": 0, "ButtType": 0, "AmmoType": 0},
            "ActiveGadjetSet": {"GadjetID": 0, "GadjetType": 0, "GadjetWork": 0}
        }
        
        self.refresh_players_list()
        self.spawn_status.config(text=f"Added player: {name}")
        
        # Select new player
        for i in range(self.players_list.size()):
            if self.players_list.get(i).startswith(name):
                self.players_list.selection_clear(0, tk.END)
                self.players_list.selection_set(i)
                self.players_list.activate(i)
                self.on_player_select(None)
                break
    
    def delete_player(self):
        if not self.selected_player:
            return
        if messagebox.askyesno("Confirm", f"Delete player '{self.selected_player}'?"):
            del self.players_data[self.selected_player]
            self.selected_player = None
            self.player_name_var.set("")
            self.refresh_players_list()
            self.spawn_status.config(text="Player deleted")
    
    def duplicate_player(self):
        if not self.selected_player:
            return
        
        base = self.players_data[self.selected_player]
        name = tk.simpledialog.askstring("Duplicate", "New player name:", initialvalue=self.selected_player + "_copy")
        if not name:
            return
        if name in self.players_data:
            messagebox.showwarning("Warning", "Player already exists")
            return
        
        import copy
        self.players_data[name] = copy.deepcopy(base)
        pos = self.players_data[name]["position"]
        pos[0] += 10
        pos[2] += 10
        
        self.refresh_players_list()
        self.spawn_status.config(text=f"Duplicated: {name}")
    
    def save_players_data(self):
        try:
            backup = self.players_data_file + ".backup"
            shutil.copy2(self.players_data_file, backup)
            
            with open(self.players_data_file, 'w', encoding='utf-8') as f:
                json.dump(self.players_data, f, indent=4, ensure_ascii=False)
            
            self.spawn_status.config(text=f"Saved! Backup: {backup}")
            messagebox.showinfo("Success", f"Players data saved!\nBackup: {backup}")
        except Exception as e:
            messagebox.showerror("Error", f"Save failed: {e}")
            self.spawn_status.config(text="Save failed")
    
    def backup_players_data(self):
        try:
            backup = self.players_data_file + ".backup"
            shutil.copy2(self.players_data_file, backup)
            messagebox.showinfo("Done", f"Backup: {backup}")
        except Exception as e:
            messagebox.showerror("Error", str(e))


def main():
    root = tk.Tk()
    app = StalkerEditor(root)
    root.mainloop()


if __name__ == "__main__":
    main()