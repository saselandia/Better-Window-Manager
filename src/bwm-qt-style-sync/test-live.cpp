// SPDX-License-Identifier: GPL-2.0-or-later
#include <QApplication>
#include <QCryptographicHash>
#include <QFile>
#include <QImage>
#include <QJsonDocument>
#include <QJsonObject>
#include <QMainWindow>
#include <QPushButton>
#include <QStyle>
#include <QTimer>
#include <QVBoxLayout>

class Probe final : public QMainWindow {
public:
    int changes = 0;
    bool event(QEvent *event) override {
        if (event->type() == QEvent::StyleChange) ++changes;
        return QMainWindow::event(event);
    }
};
int main(int argc, char **argv) {
    QApplication app(argc, argv);
    if (qEnvironmentVariableIsSet("BWM_STYLE_SYNC_CUSTOM_STYLE")) app.setStyle("Fusion");
    Probe window;
    window.resize(400, 250);
    auto *content = new QWidget;
    auto *layout = new QVBoxLayout(content);
    layout->addWidget(new QPushButton("Native Qt style fixture"));
    window.setCentralWidget(content);
    window.show();
    QTimer timer;
    QObject::connect(&timer, &QTimer::timeout, &app, [&] {
        const auto path = qEnvironmentVariable("BWM_STYLE_SYNC_PROBE");
        if (QFile::exists(path + ".quit")) { app.quit(); return; }
        QImage image(window.size(), QImage::Format_ARGB32_Premultiplied);
        image.fill(Qt::transparent);
        window.render(&image);
        const auto digest = QCryptographicHash::hash(
            QByteArrayView(reinterpret_cast<const char *>(image.constBits()), image.sizeInBytes()),
            QCryptographicHash::Sha256).toHex();
        const QJsonObject result{{"style", app.style()->name()},
            {"class", app.style()->metaObject()->className()}, {"changes", window.changes},
            {"pixels", QString::fromLatin1(digest)}, {"pid", app.applicationPid()}};
        QFile output(path + ".tmp");
        if (output.open(QIODevice::WriteOnly)) {
            output.write(QJsonDocument(result).toJson(QJsonDocument::Compact)); output.close();
            QFile::remove(path); output.rename(path);
        }
    });
    timer.start(100);
    QTimer::singleShot(20000, &app, &QApplication::quit);
    return app.exec();
}
