import sys
import subprocess
import threading
from PyQt6.QtWidgets import (QApplication, QWidget, QVBoxLayout, QHBoxLayout, 
                             QPushButton, QListWidget, QListWidgetItem, 
                             QLineEdit, QLabel, QProgressBar, QMessageBox)
from PyQt6.QtCore import Qt, pyqtSignal, QObject

class WorkerSignals(QObject):
    finished = pyqtSignal(list)
    progress = pyqtSignal(str)

class EtapYonetici(QWidget):
    def __init__(self):
        super().__init__()
        self.initUI()

    def initUI(self):
        self.setWindowTitle('Pardus ETAP - Toplu Kullanıcı Silme Aracı')
        self.setGeometry(100, 100, 500, 600)
        
        layout = QVBoxLayout()

        # Ağ Aralığı Girişi
        layout.addWidget(QLabel("Ağ Aralığı (Örn: 192.168.1.0/24):"))
        self.network_input = QLineEdit("192.168.1.0/24")
        layout.addWidget(self.network_input)

        # Admin Bilgileri
        h_layout = QHBoxLayout()
        self.admin_user = QLineEdit("etapadmin")
        self.admin_pass = QLineEdit()
        self.admin_pass.setEchoMode(QLineEdit.EchoMode.Password)
        self.admin_pass.setPlaceholderText("Admin Şifresi")
        h_layout.addWidget(QLabel("Admin:"))
        h_layout.addWidget(self.admin_user)
        h_layout.addWidget(self.admin_pass)
        layout.addLayout(h_layout)

        # Tarama Butonu
        self.scan_btn = QPushButton("Ağı Tara (Tahtaları Bul)")
        self.scan_btn.clicked.connect(self.start_scan)
        layout.addWidget(self.scan_btn)

        # Liste
        layout.addWidget(QLabel("Bulunan Tahtalar (Silmek istediklerinizi seçin):"))
        self.ip_list = QListWidget()
        layout.addWidget(self.ip_list)

        # İlerleme Çubuğu ve Durum
        self.pbar = QProgressBar()
        layout.addWidget(self.pbar)
        self.status_label = QLabel("Hazır")
        layout.addWidget(self.status_label)

        # Aksiyon Butonu
        self.delete_btn = QPushButton("SEÇİLİ TAHTALARDAN 'ogrenci' KULLANICISINI SİL")
        self.delete_btn.setStyleSheet("background-color: #e74c3c; color: white; font-weight: bold;")
        self.delete_btn.clicked.connect(self.start_deletion)
        layout.addWidget(self.delete_btn)

        self.setLayout(layout)

    def log(self, text):
        self.status_label.setText(text)

    # --- TARAMA İŞLEMLERİ ---
    def start_scan(self):
        self.ip_list.clear()
        self.scan_btn.setEnabled(False)
        self.log("Ağ taranıyor, lütfen bekleyin...")
        threading.Thread(target=self.run_scan_thread).start()

    def run_scan_thread(self):
        network = self.network_input.text()
        # Nmap ile port 22 açık cihazları bul
        cmd = f"nmap -p 22 --open {network} | grep 'Nmap scan report for' | awk '{{print $NF}}' | tr -d '()'"
        try:
            output = subprocess.check_output(cmd, shell=True).decode().splitlines()
            self.scan_finished(output)
        except:
            self.scan_finished([])

    def scan_finished(self, ips):
        self.scan_btn.setEnabled(True)
        if not ips:
            self.log("Cihaz bulunamadı!")
            return
        for ip in ips:
            item = QListWidgetItem(ip)
            item.setFlags(item.flags() | Qt.ItemFlag.ItemIsUserCheckable)
            item.setCheckState(Qt.CheckState.Checked)
            self.ip_list.addItem(item)
        self.log(f"{len(ips)} cihaz bulundu.")

    # --- SİLME İŞLEMLERİ ---
    def start_deletion(self):
        selected_ips = []
        for i in range(self.ip_list.count()):
            item = self.ip_list.item(i)
            if item.checkState() == Qt.CheckState.Checked:
                selected_ips.append(item.text())

        if not selected_ips:
            QMessageBox.warning(self, "Hata", "Lütfen en az bir tahta seçin.")
            return

        if not self.admin_pass.text():
            QMessageBox.warning(self, "Hata", "Lütfen admin şifresini girin.")
            return

        confirm = QMessageBox.question(self, "Onay", f"{len(selected_ips)} tahtadan 'ogrenci' kullanıcısı silinecek. Emin misiniz?",
                                      QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No)
        
        if confirm == QMessageBox.StandardButton.Yes:
            self.delete_btn.setEnabled(False)
            threading.Thread(target=self.run_delete_thread, args=(selected_ips,)).start()

    def run_delete_thread(self, ips):
        password = self.admin_pass.text()
        user = self.admin_user.text()
        total = len(ips)

        for index, ip in enumerate(ips):
            self.log(f"İşleniyor: {ip} ({index+1}/{total})")
            # SSH üzerinden kullanıcı silme komutu
            del_cmd = f"sshpass -p '{password}' ssh -o StrictHostKeyChecking=no {user}@{ip} 'echo {password} | sudo -S deluser --remove-home ogrenci'"
            subprocess.run(del_cmd, shell=True)
            self.pbar.setValue(int(((index + 1) / total) * 100))

        self.log("İşlem tamamlandı.")
        self.delete_btn.setEnabled(True)

if __name__ == '__main__':
    app = QApplication(sys.argv)
    ex = EtapYonetici()
    ex.show()
    sys.exit(app.exec())
