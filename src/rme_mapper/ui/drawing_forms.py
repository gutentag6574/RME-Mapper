"""Property sheets for persistent map objects."""
from __future__ import annotations

import json
from PySide6.QtCore import Qt
from PySide6.QtGui import QColor
from PySide6.QtWidgets import (QApplication,QDialog,QDialogButtonBox,QFormLayout,QHBoxLayout,QVBoxLayout,
    QCheckBox,QComboBox,QSpinBox,QDoubleSpinBox,QPushButton,QLineEdit,QPlainTextEdit,QTabWidget,
    QWidget,QLabel,QColorDialog,QInputDialog,QMessageBox)
from rme_mapper.services.drawing import STYLE,legs,metrics,vertices
from rme_mapper.ui.attachments import AttachmentPanel,words as t


def unit_options():
    return [(1,t("м²","m²")),(100,t("сот.","a")),(10000,t("га","ha")),(1000000,t("км²","km²"))]


def distance(value):
    return f"{value:.2f} "+t("м","m") if value<1000 else f"{value/1000:.3f} "+t("км","km")


def summary(r,unit=0):
    d,a=metrics(r)
    factor,suffix=unit_options()[unit]
    return (f"{a/factor:.6g} {suffix}  ·  " if a else "") + (distance(d) if d else "")


def details(record,unit=0):
    rows=[record.get("name",""),summary(record,unit)]
    d,a=metrics(record)
    if a:
        rows.extend(f"{a/f:,.6f} {u}" for f,u in unit_options())
        rows.append(t("Периметр","Perimeter")+"  "+distance(d))
    rows.append(t("Отрезок     Длина     Азимут","Leg     Length     Bearing"))
    rows.extend(f"{i:>3}     {distance(length)}     {az:.2f}°" for i,(_,_,length,az) in enumerate(legs(record),1))
    return "\n".join(rows)


def spin(lo,hi,value,decimals=0):
    b=QDoubleSpinBox() if decimals else QSpinBox()
    if decimals:
        b.setDecimals(decimals)
    b.setRange(lo,hi)
    b.setValue(value)
    return b


def buttons(dialog,layout):
    row=QDialogButtonBox(QDialogButtonBox.Ok|QDialogButtonBox.Cancel)
    row.button(QDialogButtonBox.Cancel).setText(t("Отмена","Cancel"))
    row.accepted.connect(dialog.accept)
    row.rejected.connect(dialog.reject)
    layout.addWidget(row)


class Color(QPushButton):
    def __init__(self,color):
        super().__init__()
        self.set_color(color)
        self.clicked.connect(self.pick)

    def set_color(self,value):
        c=QColor(value)
        self.setText(c.name())
        ink="white" if c.lightness()<135 else "#122330"
        self.setStyleSheet(f"background:{c.name()}; color:{ink}; border-radius:5px; padding:5px")

    def pick(self):
        c=QColorDialog.getColor(QColor(self.text()),self)
        if c.isValid():
            self.set_color(c.name())


class ShapeForm(QDialog):
    def __init__(self,editor,r):
        super().__init__(editor.w)
        self.editor=editor
        self.setWindowTitle(t("Свойства объекта","Object properties"))
        self.resize(490,475)
        layout=QVBoxLayout(self)
        self.tabs=QTabWidget()
        layout.addWidget(self.tabs)
        info=QWidget()
        self.tabs.addTab(info,t("Объект","Object"))
        form=QFormLayout(info)
        self.name=QLineEdit(r.get("name",""))
        self.name.setMaxLength(256)
        form.addRow(t("Название","Name"),self.name)
        self.folder=QComboBox()
        self.folder.setEditable(True)
        self.folder.addItems(sorted(editor.folders()))
        self.folder.setCurrentText(r.get("folder",""))
        self.folder.lineEdit().setPlaceholderText(t("Группа / подпапка","Group / folder"))
        form.addRow(t("Группа","Group"),self.folder)
        self.description=QPlainTextEdit(r.get("description",""))
        form.addRow(t("Описание","Description"),self.description)
        self.lock=QCheckBox(t("Заблокировать изменения","Lock editing"))
        self.lock.setChecked(bool(r.get("locked")))
        form.addRow(self.lock)
        style=QWidget()
        self.tabs.addTab(style,t("Оформление","Style"))
        form=QFormLayout(style)
        self.colors={"color":Color("#007e79"),"fill":Color("#15af97")}
        self.values={"width":spin(1,20,3),"alpha":spin(0,100,22),"opacity":spin(0,100,100),"font":spin(6,72,12)}
        self.flags={k:QCheckBox(v) for k,v in (("label",t("Название","Label")),("metrics",t("Размеры","Measures")),("hatch",t("Штриховка","Hatch")))}
        self.dash=QComboBox()
        for key,label in [("solid",t("Сплошная","Solid")),("dash",t("Пунктир","Dashed")),("dashdot",t("Штрихпунктир","Dash-dot"))]:
            self.dash.addItem(label,key)
        self.templates=QComboBox()
        self.templates.addItem(t("Выбрать шаблон","Choose preset"))
        self.saved=json.loads(editor.settings._get_str("drawing/styles","{}"))
        self.templates.addItems(sorted(self.saved))
        self.templates.activated.connect(lambda i:self.load(self.saved[self.templates.itemText(i)]) if i else None)
        save=QPushButton(t("Сохранить шаблон","Save preset"))
        save.clicked.connect(self.save)
        form.addRow(self.templates,save)
        form.addRow(t("Цвет","Color"),self.colors["color"])
        form.addRow(t("Толщина, пикс.","Width, px"),self.values["width"])
        form.addRow(t("Линия","Line"),self.dash)
        form.addRow(t("Заливка","Fill"),self.colors["fill"])
        form.addRow(t("Плотность заливки, %","Fill opacity, %"),self.values["alpha"])
        form.addRow(t("Видимость, %","Opacity, %"),self.values["opacity"])
        form.addRow(t("Шрифт, пт","Font, pt"),self.values["font"])
        flags=QHBoxLayout()
        for box in self.flags.values():
            flags.addWidget(box)
        form.addRow(flags)
        self.load(r)
        self.files=AttachmentPanel(self,list(r.get("attachments",[])))
        self.tabs.addTab(self.files,t("Вложения","Files"))
        if r["kind"]!="text":
            page=QWidget()
            row=QVBoxLayout(page)
            text=QPlainTextEdit(details(r,editor.unit))
            text.setReadOnly(True)
            row.addWidget(text)
            copy=QPushButton(t("Копировать результаты","Copy results"))
            copy.clicked.connect(lambda:QApplication.clipboard().setText(text.toPlainText()))
            row.addWidget(copy)
            self.tabs.addTab(page,t("Измерения","Measures"))
        buttons(self,layout)

    def load(self,r):
        data={**STYLE,**r}
        for k,b in self.colors.items():
            b.set_color(data[k])
        for k,b in self.values.items():
            b.setValue(data[k])
        for k,b in self.flags.items():
            b.setChecked(bool(data[k]))
        self.dash.setCurrentIndex(max(0,self.dash.findData(data["dash"])))

    def style_data(self):
        return dict({k:b.text() for k,b in self.colors.items()},
                    **{k:b.value() for k,b in self.values.items()},
                    **{k:b.isChecked() for k,b in self.flags.items()},dash=self.dash.currentData())

    def save(self):
        name,ok=QInputDialog.getText(self,t("Шаблон","Preset"),t("Название","Name"))
        if ok and name.strip():
            if name not in self.saved:
                self.templates.addItem(name)
            self.saved[name]=self.style_data()
            self.editor.settings._set_str("drawing/styles",json.dumps(self.saved,ensure_ascii=False))
            self.templates.setCurrentText(name)

    def accept(self):
        if not self.name.text().strip():
            self.name.setFocus()
            return
        try:
            self.files.commit()
        except OSError as error:
            QMessageBox.warning(self,self.windowTitle(),str(error))
            return
        self.changes=dict(self.style_data(),name=self.name.text().strip(),folder=self.folder.currentText().strip(" /"),
            description=self.description.toPlainText(),locked=self.lock.isChecked(),attachments=self.files.paths)
        super().accept()
