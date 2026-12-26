"""Select the scope of one passive Hypervision session."""
from PySide6.QtCore import Qt
from PySide6.QtWidgets import (QCheckBox, QDialog, QHBoxLayout, QLabel,
    QLineEdit, QListWidget, QListWidgetItem, QPushButton, QVBoxLayout)

import controle as win
from hv_windows import choices
from hypervision import classify


class Setup(QDialog):
    def __init__(self, parent, goal, previous, provider):
        super().__init__(parent, Qt.Tool | Qt.WindowStaysOnTopHint)
        self.setWindowTitle('Hypervision')
        self.setFixedWidth(440)
        self.provider = provider
        self.targets = []
        self.setStyleSheet("""
            QDialog {background:#1e2024}
            QWidget {color:#f3f5f8;font:14px 'Segoe UI'}
            QLineEdit,QListWidget {background:#15171a;border:1px solid #41454c;
                border-radius:9px;padding:7px}
            QListWidget::item {padding:4px}
            QListWidget::item:selected {background:#303a47}
            QPushButton {background:#363940;border:0;border-radius:14px;padding:6px 16px}
            QPushButton#start {background:#1764ac}
            QPushButton:disabled {color:#929ba5}
            QLabel#note {font-size:12px;color:#c7cbd2}
        """)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(18,16,18,16)
        layout.setSpacing(10)
        layout.addWidget(QLabel('Quando devo avisar?'))
        self.goal = QLineEdit(goal)
        self.goal.setPlaceholderText('Ex. Quando aparecer “Download concluído”')
        self.goal.setMaxLength(500)
        layout.addWidget(self.goal)
        layout.addWidget(QLabel('Monitor inteiro e até 3 janelas em segundo plano'))
        self.windows = QListWidget()
        self.windows.setFixedHeight(148)
        layout.addWidget(self.windows)
        self.ai = QCheckBox('Pedir análise técnica à IA ao terminar')
        self.ai.setChecked(True)
        layout.addWidget(self.ai)
        self.note = QLabel()
        self.note.setObjectName('note')
        self.note.setTextFormat(Qt.PlainText)
        self.note.setWordWrap(True)
        layout.addWidget(self.note)
        buttons = QHBoxLayout()
        cancel = QPushButton('Cancelar')
        cancel.clicked.connect(self.reject)
        self.start = QPushButton('Observar')
        self.start.setObjectName('start')
        self.start.clicked.connect(self.accept)
        self.start.setDefault(True)
        buttons.addStretch()
        buttons.addWidget(cancel)
        buttons.addWidget(self.start)
        layout.addLayout(buttons)
        entries = choices()
        entries.sort(key=lambda row: (row[0].hwnd,row[0].pid) != previous)
        for target, title in entries:
            label = target.name + '  ·  ' + title
            if win.user.IsIconic(target.hwnd):
                label = 'Minimizada  ·  ' + label
            item = QListWidgetItem(label)
            item.setToolTip(label)
            item.setData(Qt.UserRole, target)
            item.setCheckState(Qt.Unchecked)
            self.windows.addItem(item)
        self.windows.itemChanged.connect(self.toggle)
        self.goal.textChanged.connect(self.update_note)
        self.ai.toggled.connect(self.update_note)
        self.update_note()
        self.goal.setFocus()

    def toggle(self, item):
        target = item.data(Qt.UserRole)
        if item.checkState() == Qt.Checked:
            if len(self.targets) == 3:
                item.setCheckState(Qt.Unchecked)
                return
            self.targets.append(target)
        elif target in self.targets:
            self.targets.remove(target)
        self.update_note()

    def update_note(self):
        goal = self.goal.text().strip()
        kind, phrase = classify(goal)
        self.ai.setVisible(kind == 'crash')
        ready = bool(goal)
        if kind == 'crash':
            ready = bool(self.targets)
            message = ('Jogo monitorado · ' + self.targets[0].name if ready else
                       'Marque primeiro o jogo que deseja acompanhar.')
            if self.ai.isChecked():
                message += ' ' + self.provider + ' recebe o resumo técnico após a saída.'
        elif kind == 'text':
            message = 'Busca local pelo texto entre aspas.'
            ready = bool(phrase.strip())
        else:
            message = ('Para reconhecer cenas, ' + self.provider +
                       ' recebe imagens do monitor e das janelas marcadas, no máximo uma vez a cada 12 s. '
                       'Para buscar texto localmente, use aspas.')
        self.start.setEnabled(ready)
        self.note.setText(message)
