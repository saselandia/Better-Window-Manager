// SPDX-License-Identifier: GPL-2.0-or-later
// KDE 6.7 avoids setStyle() when the style name is unchanged. Kvantum loads its
// theme in its constructor, so a new Kvantum theme needs a fresh style instance.
#include <QApplication>
#include <QCryptographicHash>
#include <QDBusConnection>
#include <QFile>
#include <QGenericPlugin>
#include <QStandardPaths>
#include <QStyle>
#include <QStyleFactory>
#include <QTimer>
#include <KConfigGroup>
#include <KSharedConfig>

class StyleSync final : public QObject {
    Q_OBJECT
public:
    StyleSync() {
        // QApplication removes its -style argument before generic plugins are
        // created; /proc retains the original argv on the Linux BWM session.
        QFile commandLine("/proc/self/cmdline");
        const auto arguments = commandLine.open(QIODevice::ReadOnly)
            ? commandLine.readAll().split('\0') : QList<QByteArray>();
        for (const auto &argument : arguments)
            if (argument == "-style" || argument.startsWith("-style=")) m_explicitStyle = true;
        // Generic plugins are created while QGuiApplication is constructing.
        // QApplication and the platform's initial style exist on the next turn.
        QTimer::singleShot(0, this, &StyleSync::initialize);
    }
private:
    void initialize() {
        if (!qobject_cast<QApplication *>(qApp) ||
            !qEnvironmentVariable("QT_QPA_PLATFORMTHEME").startsWith("kde") ||
            !qEnvironmentVariableIsEmpty("QT_STYLE_OVERRIDE") || m_explicitStyle) return;
        const auto arguments = QCoreApplication::arguments();
        for (const auto &argument : arguments)
            if (argument == "-style" || argument.startsWith("-style=")) return;
        const auto config = QStandardPaths::writableLocation(QStandardPaths::GenericConfigLocation);
        m_file = config + "/Kvantum/kvantum.kvconfig";
        m_signature = signature();
        m_timer.setSingleShot(true);
        m_timer.setInterval(150);
        connect(&m_timer, &QTimer::timeout, this, &StyleSync::refresh);
        QDBusConnection::sessionBus().connect({}, "/KGlobalSettings", "org.kde.KGlobalSettings",
                                             "notifyChange", this, SLOT(settingsChanged(int,int)));
        // The existing KDE bridge watches Kvantum once for the entire session.
        // An inotify instance per Qt app would exhaust Linux's user quota.
        QDBusConnection::sessionBus().connect({}, "/QtStyleSync", "org.bwm.QtStyleSync",
                                             "configChanged", this, SLOT(configurationChanged()));
    }
    QByteArray signature() const {
        QFile file(m_file);
        return file.open(QIODevice::ReadOnly)
            ? QCryptographicHash::hash(file.readAll(), QCryptographicHash::Sha256) : QByteArray();
    }
    void schedule() { m_timer.start(); }
    void refresh() {
        const auto next = signature();
        if (next == m_signature) return;
        m_signature = next;
        const auto config = KSharedConfig::openConfig("kdeglobals");
        config->reparseConfiguration();
        const auto wanted = KConfigGroup(config, "KDE").readEntry("widgetStyle", QString());
        auto *application = qobject_cast<QApplication *>(qApp);
        auto *current = application ? application->style() : nullptr;
        const auto isKvantum=[](const QString &name) {
            return name.compare("kvantum",Qt::CaseInsensitive)==0 || name.compare("kvantum-dark",Qt::CaseInsensitive)==0;
        };
        if (!current || !isKvantum(wanted) || !isKvantum(current->name())) return;
        // Only reload the active, unwrapped Kvantum style. Applications owning a
        // proxy/custom style retain it; the native KDE integration handles other styles.
        if (QByteArray(current->metaObject()->className()) != "Kvantum::Style") return;
        if (auto *replacement = QStyleFactory::create(current->name())) {
            application->setStyle(replacement);
        }
    }
private Q_SLOTS:
    void settingsChanged(int type, int) { if (type == 2) schedule(); }
    void configurationChanged() { schedule(); }
private:
    QString m_file;
    QByteArray m_signature;
    QTimer m_timer;
    bool m_explicitStyle = false;
};

class BwmStyleSyncPlugin final : public QGenericPlugin {
    Q_OBJECT
    Q_PLUGIN_METADATA(IID "org.qt-project.Qt.QGenericPluginFactoryInterface" FILE "stylesync.json")
public:
    QObject *create(const QString &key, const QString &) override {
        return key.compare("bwmstylesync", Qt::CaseInsensitive) == 0 ? new StyleSync : nullptr;
    }
};
#include "stylesync.moc"
