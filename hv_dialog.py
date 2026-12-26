"""Select a condition, optional one-shot action and sources for Hypervision."""
from PySide6.QtCore import Qt
from PySide6.QtWidgets import (QCheckBox, QDialog, QHBoxLayout, QLabel,
    QLineEdit, QListWidget, QListWidgetItem, QPushButton, QVBoxLayout)

import controle as win
from hv_windows import choices
from hypervision import classify, split_request, FAILURE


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
        layout.addWidget(QLabel('O que devo observar?'))
        condition, action = split_request(goal)
        self.goal = QLineEdit(condition)
        self.goal.setPlaceholderText('Ex. Quando aparecer “Download concluído”')
        self.goal.setMaxLength(1010)
        layout.addWidget(self.goal)
        layout.addWidget(QLabel('O que fazer quando acontecer?'))
        self.action = QLineEdit(action)
        self.action.setPlaceholderText('Deixe vazio para só avisar')
        layout.addWidget(self.action)
        self.scope = QLabel()
        layout.addWidget(self.scope)
        self.windows = QListWidget()
        self.windows.setFixedHeight(148)
        layout.addWidget(self.windows)
        self.ai = QCheckBox('Pedir análise técnica à IA ao terminar')
        self.ai.setChecked(not action)
        self.ai_edited = False
        self.ai.clicked.connect(self.remember_choice)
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
        self.start.clicked.connect(self.review)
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
        self.action.textChanged.connect(self.action_changed)
        self.ai.toggled.connect(self.update_note)
        self.update_note()
        self.goal.setFocus()

    def remember_choice(self):
        self.ai_edited = True

    def action_changed(self):
        if not self.ai_edited:
            self.ai.setChecked(not self.action.text().strip())
        self.update_note()

    def review(self):
        # If a complete sentence was pasted into the condition field, show
        # the split before starting a session that can take control.
        if not self.action.text().strip():
            condition, action = split_request(self.goal.text())
            if action:
                self.goal.setText(condition)
                self.action.setText(action)
                self.action.setFocus()
                return
        self.accept()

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
        armed = bool(self.action.text().strip())
        kind, phrase = classify(goal)
        if kind == 'crash':
            self.scope.setText('Escolha o processo a acompanhar')
        elif armed:
            self.scope.setText('Só nas janelas marcadas' if self.targets else 'Monitor inteiro ou até 3 janelas')
        else:
            self.scope.setText('Monitor inteiro e até 3 janelas em segundo plano')
        self.start.setText('Observar e agir' if armed else 'Observar')
        self.ai.setVisible(kind == 'crash')
        ready = bool(goal)
        if kind == 'crash':
            ready = bool(self.targets)
            message = ('Jogo monitorado · ' + self.targets[0].name if ready else
                       'Marque primeiro o jogo que deseja acompanhar.')
            if self.ai.isChecked():
                message += ' ' + self.provider + ' recebe o resumo técnico após a saída.'
            if armed and FAILURE.search(win.fold(goal)):
                message += ' A ação exige falha confirmada pelo Windows.'
        elif kind == 'text':
            message = 'Busca local pelo texto entre aspas.'
            ready = bool(phrase.strip())
        else:
            sources = ('das janelas marcadas' if armed and self.targets else
                       'do monitor e das janelas marcadas' if self.targets else 'do monitor')
            message = ('Para reconhecer cenas, ' + self.provider +
                       ' recebe imagens ' + sources + ', no máximo uma vez a cada 12 s. '
                       'Para buscar texto localmente, use aspas.')
        if armed:
            message += ' Executa uma vez. O controle pode enviar a tela a ' + self.provider + '.'
        self.start.setEnabled(ready)
        self.note.setText(message)
