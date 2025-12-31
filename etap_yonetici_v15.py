import sys, subprocess, threading, os, json, time, tempfile
from PyQt6.QtWidgets import (QApplication, QWidget, QVBoxLayout, QHBoxLayout, 
                             QPushButton, QListWidget, QListWidgetItem, QGroupBox,
                             QLineEdit, QLabel, QProgressBar, QMessageBox, QFileDialog, 
                             QTimeEdit, QCheckBox, QTableWidget, QTableWidgetItem, QHeaderView,
                             QTabWidget, QScrollArea, QGridLayout, QFrame)
from PyQt6.QtCore import Qt, QTimer, QTime, QDate

# PARDUS KURUMSAL TASARIM
PARDUS_STYLE = """
    QWidget { background-color: #f5f6fa; font-family: 'Segoe UI'; font-size: 13px; color: #2f3640; }
    QTabWidget::pane { border: 1px solid #dcdde1; background: white; border-radius: 5px; }
    QTabBar::tab { background: #dcdde1; padding: 10px 20px; border-top-left-radius: 5px; border-top-right-radius: 5px; margin-right: 2px; }
    QTabBar::tab:selected { background: #2980b9; color: white; }
    QGroupBox { font-weight: bold; border: 2px solid #dcdde1; border-radius: 8px; margin-top: 10px; padding: 10px; background-color: white; }
    QGroupBox::title { subcontrol-origin: margin; left: 10px; padding: 0 5px; color: #2980b9; }
    QPushButton { background-color: #2980b9; color: white; border-radius: 5px; padding: 7px; font-weight: bold; }
    QPushButton:hover { background-color: #3498db; }
    QPushButton#danger { background-color: #c0392b; }
    QPushButton#success { background-color: #27ae60; }
    QPushButton#warning { background-color: #f39c12; }
"""

CONFIG_FILE = "etap_mega_config.json"

class EtapMasterMega(QWidget):
    def __init__(self):
        super().__init__()
        self.devices = {} 
        self.zil_aktif = False
        self.selected_wp = ""
        self.selected_deb = ""
        self.editing_row = -1 # Düzenleme modunu takip eder
        
        self.initUI()
        self.load_data()
        
        # Otomasyon için Timer (Her dakika kontrol eder)
        self.timer = QTimer()
        self.timer.timeout.connect(self.check_automation)
        self.timer.start(60000)

    def initUI(self):
        self.setWindowTitle('Pardus ETAP Master Kontrol Merkezi v15')
        self.setGeometry(50, 50, 1150, 950)
        self.setStyleSheet(PARDUS_STYLE)
        
        main_layout = QVBoxLayout()
        
        # --- 1. BÖLÜM: BAĞLANTI AYARLARI ---
        top_group = QGroupBox("Bağlantı Ayarları")
        top_l = QGridLayout()
        
        self.net_in = QLineEdit("192.168.1.0/24")
        self.user_in = QLineEdit("etapadmin")
        self.pwd_in = QLineEdit("etap+pardus!")
        self.pwd_in.setEchoMode(QLineEdit.EchoMode.Password)
        self.btn_scan = QPushButton("Ağı Tara ve Bul")
        self.btn_scan.clicked.connect(self.scan_network)

        top_l.addWidget(QLabel("Ağ Aralığı:"), 0, 0)
        top_l.addWidget(self.net_in, 0, 1)
        top_l.addWidget(QLabel("Kullanıcı:"), 0, 2)
        top_l.addWidget(self.user_in, 0, 3)
        top_l.addWidget(QLabel("Şifre:"), 0, 4)
        top_l.addWidget(self.pwd_in, 0, 5)
        top_l.addWidget(self.btn_scan, 0, 6)
        
        top_group.setLayout(top_l)
        main_layout.addWidget(top_group)

        self.tabs = QTabWidget()
        
        # --- SEKME 1: ANA KONTROLLER ---
        self.tab_main = QWidget(); main_l = QVBoxLayout()
        self.ip_list = QListWidget(); self.ip_list.setSelectionMode(QListWidget.SelectionMode.MultiSelection)
        main_l.addWidget(QLabel("İşlem yapılacak tahtaları seçin (Çoklu seçim Ctrl+Tık):"))
        main_l.addWidget(self.ip_list)
        
        btn_h = QHBoxLayout()
        b1 = QPushButton("Uyandır (WoL)"); b1.clicked.connect(self.wake_devices)
        b2 = QPushButton("Kilitle"); b2.clicked.connect(lambda: self.run_action("lock"))
        b3 = QPushButton("Kapat"); b3.setObjectName("danger"); b3.clicked.connect(lambda: self.run_action("off"))
        b4 = QPushButton("İnterneti Kes"); b4.clicked.connect(lambda: self.run_action("net_off"))
        b5 = QPushButton("İnterneti Aç"); b5.setObjectName("success"); b5.clicked.connect(lambda: self.run_action("net_on"))
        btn_h.addWidget(b1); btn_h.addWidget(b2); btn_h.addWidget(b3); btn_h.addWidget(b4); btn_h.addWidget(b5)
        main_l.addLayout(btn_h); self.tab_main.setLayout(main_l); self.tabs.addTab(self.tab_main, "Ana Kontroller")

        # --- SEKME 2: ZİL MODU ---
        self.tab_zil = QWidget(); zil_l = QVBoxLayout()
        days_h = QHBoxLayout()
        self.days_cb = {d: QCheckBox(d) for d in ["Pzt", "Sal", "Çar", "Per", "Cum", "Cmt", "Paz"]}
        for cb in self.days_cb.values(): days_h.addWidget(cb)
        zil_l.addLayout(days_h)
        
        self.sched_table = QTableWidget(0, 2); self.sched_table.setHorizontalHeaderLabels(["Saat", "İşlem"])
        self.sched_table.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.Stretch)
        self.sched_table.setSelectionBehavior(QTableWidget.SelectionBehavior.SelectRows)
        zil_l.addWidget(self.sched_table)
        
        add_h = QHBoxLayout()
        self.time_in = QTimeEdit(QTime(8, 30))
        self.type_in = QListWidget(); self.type_in.addItems(["Ders Başı (Mesaj)", "Teneffüs (Kilitle)"]); self.type_in.setFixedHeight(50)
        
        self.btn_add_action = QPushButton("Ekle")
        self.btn_add_action.clicked.connect(self.add_sched)
        btn_edit = QPushButton("Düzenle"); btn_edit.clicked.connect(self.edit_sched)
        btn_del = QPushButton("Sil"); btn_del.setObjectName("danger"); btn_del.clicked.connect(self.delete_sched)
        
        add_h.addWidget(self.time_in); add_h.addWidget(self.type_in)
        add_h.addWidget(self.btn_add_action); add_h.addWidget(btn_edit); add_h.addWidget(btn_del)
        zil_l.addLayout(add_h)
        
        self.btn_zil_toggle = QPushButton("OTOMASYONU BAŞLAT"); self.btn_zil_toggle.clicked.connect(self.toggle_zil)
        btn_save = QPushButton("Ayarları Kaydet"); btn_save.setObjectName("success"); btn_save.clicked.connect(self.save_data)
        zil_l.addWidget(self.btn_zil_toggle); zil_l.addWidget(btn_save)
        self.tab_zil.setLayout(zil_l); self.tabs.addTab(self.tab_zil, "Zil Modu")

        # --- SEKME 3: İZLEME VE SAĞLIK ---
        self.tab_mon = QWidget(); mon_l = QVBoxLayout()
        self.health_table = QTableWidget(0, 4); self.health_table.setHorizontalHeaderLabels(["IP", "Isı", "RAM", "Disk"])
        self.health_table.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.Stretch)
        mon_l.addWidget(self.health_table)
        
        self.scroll = QScrollArea(); self.thumb_widget = QWidget(); self.thumb_grid = QGridLayout(self.thumb_widget)
        self.scroll.setWidget(self.thumb_widget); self.scroll.setWidgetResizable(True)
        mon_l.addWidget(self.scroll)
        btn_refresh = QPushButton("GÜNCELLE"); btn_refresh.clicked.connect(self.refresh_monitor)
        mon_l.addWidget(btn_refresh); self.tab_mon.setLayout(mon_l); self.tabs.addTab(self.tab_mon, "İzleme & Sağlık")

        # --- SEKME 4: GÜVENLİK VE DAĞITIM ---
        self.tab_sec = QWidget(); sec_l = QVBoxLayout()
        
        # .deb Dağıtıcı
        deb_group = QGroupBox("Yazılım Dağıtıcı (.deb)")
        deb_h = QHBoxLayout(); self.deb_lbl = QLabel("Paket seçilmedi..."); btn_deb_pick = QPushButton("Seç")
        btn_deb_pick.clicked.connect(self.pick_deb); btn_deb_inst = QPushButton("Tümüne Kur")
        btn_deb_inst.clicked.connect(lambda: self.run_action("deb_install"))
        deb_h.addWidget(btn_deb_pick); deb_h.addWidget(self.deb_lbl); deb_h.addWidget(btn_deb_inst)
        deb_group.setLayout(deb_h); sec_l.addWidget(deb_group)

        # Wallpaper (Cinnamon Kilitli)
        wp_group = QGroupBox("Kurumsal Duyuru / Wallpaper (Cinnamon Kilitli)")
        wp_h = QHBoxLayout(); self.wp_lbl = QLabel("Resim seçilmedi..."); btn_wp_pick = QPushButton("Seç")
        btn_wp_pick.clicked.connect(self.pick_wp); btn_wp_set = QPushButton("KİLİTLE VE YAYINLA")
        btn_wp_set.clicked.connect(lambda: self.run_action("wallpaper_lock"))
        wp_h.addWidget(btn_wp_pick); wp_h.addWidget(self.wp_lbl); wp_h.addWidget(btn_wp_set)
        wp_group.setLayout(wp_h); sec_l.addWidget(wp_group)

        # USB & Şifre
        extra_group = QGroupBox("Sistem Güvenliği")
        extra_h = QHBoxLayout()
        btn_usb_lock = QPushButton("USB Kilitle"); btn_usb_lock.clicked.connect(lambda: self.run_action("usb_lock"))
        btn_usb_unlock = QPushButton("USB Aç"); btn_usb_unlock.clicked.connect(lambda: self.run_action("usb_unlock"))
        self.target_user = QLineEdit("ogrenci"); self.new_pwd = QLineEdit(); self.new_pwd.setPlaceholderText("Yeni Şifre")
        btn_pwd = QPushButton("Şifre Değiştir"); btn_pwd.clicked.connect(lambda: self.run_action("password"))
        extra_h.addWidget(btn_usb_lock); extra_h.addWidget(btn_usb_unlock); extra_h.addWidget(self.target_user); extra_h.addWidget(self.new_pwd); extra_h.addWidget(btn_pwd)
        extra_group.setLayout(extra_h); sec_l.addWidget(extra_group)

        self.tab_sec.setLayout(sec_l); self.tabs.addTab(self.tab_sec, "Güvenlik & Dağıtım")

        main_layout.addWidget(self.tabs)
        self.pbar = QProgressBar(); main_layout.addWidget(self.pbar)
        self.status = QLabel("Hazır."); main_layout.addWidget(self.status); self.setLayout(main_layout)

    # --- MANTIK FONKSİYONLARI ---
    def scan_network(self):
        self.ip_list.clear(); self.devices = {}
        def task():
            net = self.net_in.text()
            try:
                # nmap kurulu olmalıdır
                out = subprocess.check_output(f"nmap -sn {net}", shell=True).decode()
                for sec in out.split("Nmap scan report for ")[1:]:
                    ip = sec.splitlines()[0].split()[-1].strip("()")
                    if ip:
                        self.devices[ip] = ip
                        self.ip_list.addItem(f"IP: {ip}")
            except Exception as e:
                print(f"Tarama hatası: {e}")
        threading.Thread(target=task).start()

    def run_action(self, mode):
        ips = [i.text().split("|")[0].replace("IP:", "").strip() for i in self.ip_list.selectedItems()]
        if not ips: 
            QMessageBox.warning(self, "Hata", "Lütfen en az bir tahta seçin.")
            return
        threading.Thread(target=self.execute_ssh_multi, args=(mode, ips)).start()

    def execute_ssh_multi(self, mode, ips):
        pwd = self.pwd_in.text()
        user = self.user_in.text()
        total = len(ips)

        # Wallpaper Kilitleme Hazırlığı
        local_kf = None; local_lf = None
        remote_wp_path = "/usr/share/backgrounds/kurumsal_kilitli.jpg"
        
        if mode == "wallpaper_lock":
            kf_content = f"[org/cinnamon/desktop/background]\npicture-uri='file://{remote_wp_path}'\npicture-options='zoom'\n"
            lf_content = "/org/cinnamon/desktop/background/picture-uri\n/org/cinnamon/desktop/background/picture-options\n"
            local_kf = tempfile.NamedTemporaryFile(mode='w', delete=False); local_kf.write(kf_content); local_kf.close()
            local_lf = tempfile.NamedTemporaryFile(mode='w', delete=False); local_lf.write(lf_content); local_lf.close()

        for i, ip in enumerate(ips):
            ssh_base = f"sshpass -p '{pwd}' ssh -o StrictHostKeyChecking=no {user}@{ip}"
            scp_base = f"sshpass -p '{pwd}' scp -o StrictHostKeyChecking=no"
            cmd = ""
            
            try:
                if mode == "lock": cmd = f"{ssh_base} 'export DISPLAY=:0; cinnamon-screensaver-command -l'"
                elif mode == "off": cmd = f"{ssh_base} 'echo {pwd} | sudo -S poweroff'"
                elif mode == "net_off": cmd = f"{ssh_base} 'echo {pwd} | sudo -S iptables -F && echo {pwd} | sudo -S iptables -A OUTPUT -p tcp --dport 22 -j ACCEPT && echo {pwd} | sudo -S iptables -P OUTPUT DROP'"
                elif mode == "net_on": cmd = f"{ssh_base} 'echo {pwd} | sudo -S iptables -F && echo {pwd} | sudo -S iptables -P OUTPUT ACCEPT'"
                elif mode == "usb_lock": cmd = f"{ssh_base} 'echo {pwd} | sudo -S modprobe -r usb-storage'"
                elif mode == "usb_unlock": cmd = f"{ssh_base} 'echo {pwd} | sudo -S modprobe usb-storage'"
                elif mode == "password": cmd = f"{ssh_base} 'echo \"{self.target_user.text()}:{self.new_pwd.text()}\" | sudo chpasswd'"
                elif mode == "deb_install":
                    subprocess.run(f"{scp_base} '{self.selected_deb}' {user}@{ip}:/tmp/p.deb", shell=True)
                    cmd = f"{ssh_base} 'echo {pwd} | sudo -S dpkg -i /tmp/p.deb || sudo apt -f install -y'"
                elif mode == "wallpaper_lock":
                    subprocess.run(f"{scp_base} '{self.selected_wp}' {user}@{ip}:/tmp/wp_img", shell=True)
                    subprocess.run(f"{scp_base} '{local_kf.name}' {user}@{ip}:/tmp/wp_kf", shell=True)
                    subprocess.run(f"{scp_base} '{local_lf.name}' {user}@{ip}:/tmp/wp_lf", shell=True)
                    remote_logic = (f"mv /tmp/wp_img {remote_wp_path}; mkdir -p /etc/dconf/db/local.d/locks; "
                                    f"mv /tmp/wp_kf /etc/dconf/db/local.d/99-kurumsal; "
                                    f"mv /tmp/wp_lf /etc/dconf/db/local.d/locks/wp-lock; dconf update")
                    cmd = f"{ssh_base} 'echo {pwd} | sudo -S bash -c \"{remote_logic}\"'"
                
                if cmd: subprocess.run(cmd, shell=True)
            except Exception as e: print(f"Hata {ip}: {e}")
            self.pbar.setValue(int(((i+1)/total)*100))

        if local_kf: os.remove(local_kf.name); os.remove(local_lf.name)
        self.status.setText("İşlem tamamlandı.")

    # --- ZİL YÖNETİMİ (YENİ) ---
    def add_sched(self):
        time_val = self.time_in.time().toString("HH:mm")
        if not self.type_in.currentItem(): return
        type_val = self.type_in.currentItem().text()

        if self.editing_row != -1:
            self.sched_table.setItem(self.editing_row, 0, QTableWidgetItem(time_val))
            self.sched_table.setItem(self.editing_row, 1, QTableWidgetItem(type_val))
            self.editing_row = -1
            self.btn_add_action.setText("Ekle"); self.btn_add_action.setObjectName("")
        else:
            r = self.sched_table.rowCount(); self.sched_table.insertRow(r)
            self.sched_table.setItem(r, 0, QTableWidgetItem(time_val))
            self.sched_table.setItem(r, 1, QTableWidgetItem(type_val))
        self.btn_add_action.setStyleSheet("")

    def edit_sched(self):
        curr = self.sched_table.currentRow()
        if curr >= 0:
            self.time_in.setTime(QTime.fromString(self.sched_table.item(curr, 0).text(), "HH:mm"))
            self.editing_row = curr
            self.btn_add_action.setText("Güncelle"); self.btn_add_action.setObjectName("warning")
            self.btn_add_action.setStyleSheet("background-color: #f39c12;")
        else: QMessageBox.warning(self, "Hata", "Satır seçin.")

    def delete_sched(self):
        curr = self.sched_table.currentRow()
        if curr >= 0: self.sched_table.removeRow(curr)

    def toggle_zil(self):
        self.zil_aktif = not self.zil_aktif
        self.btn_zil_toggle.setText("ZİL AKTİF" if self.zil_aktif else "OTOMASYONU BAŞLAT")
        self.btn_zil_toggle.setStyleSheet("background-color: #27ae60;" if self.zil_aktif else "")

    def check_automation(self):
        if not self.zil_aktif: return
        day = ["Pzt", "Sal", "Çar", "Per", "Cum", "Cmt", "Paz"][QDate.currentDate().dayOfWeek()-1]
        if not self.days_cb[day].isChecked(): return
        now = QTime.currentTime().toString("HH:mm")
        ips = [self.ip_list.item(i).text().split("|")[0].replace("IP:", "").strip() for i in range(self.ip_list.count())]
        for i in range(self.sched_table.rowCount()):
            if self.sched_table.item(i, 0).text() == now:
                action = "lock" if "Kilitle" in self.sched_table.item(i, 1).text() else "msg"
                threading.Thread(target=self.execute_ssh_multi, args=(action, ips)).start()

    # --- DİĞER ---
    def pick_deb(self):
        p, _ = QFileDialog.getOpenFileName(self, "Paket Seç"); self.selected_deb = p; self.deb_lbl.setText(os.path.basename(p))
    def pick_wp(self):
        p, _ = QFileDialog.getOpenFileName(self, "Resim Seç"); self.selected_wp = p; self.wp_lbl.setText(os.path.basename(p))
    def wake_devices(self): pass
    def refresh_monitor(self): pass
    
    def save_data(self):
        d = {"ag": self.net_in.text(), "kull": self.user_in.text(), "gunler": {k: v.isChecked() for k, v in self.days_cb.items()}, 
             "prog": [[self.sched_table.item(i,0).text(), self.sched_table.item(i,1).text()] for i in range(self.sched_table.rowCount())]}
        with open(CONFIG_FILE, "w") as f: json.dump(d, f)
        QMessageBox.information(self, "Başarılı", "Ayarlar kaydedildi.")

    def load_data(self):
        if os.path.exists(CONFIG_FILE):
            with open(CONFIG_FILE, "r") as f:
                d = json.load(f); self.net_in.setText(d.get("ag")); self.user_in.setText(d.get("kull", "etapadmin"))
                for k, v in d.get("gunler", {}).items(): self.days_cb[k].setChecked(v)
                for r in d.get("prog", []):
                    row = self.sched_table.rowCount(); self.sched_table.insertRow(row)
                    self.sched_table.setItem(row, 0, QTableWidgetItem(r[0])); self.sched_table.setItem(row, 1, QTableWidgetItem(r[1]))

if __name__ == '__main__':
    app = QApplication(sys.argv); ex = EtapMasterMega(); ex.show(); sys.exit(app.exec())
