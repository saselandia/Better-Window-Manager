// SPDX-License-Identifier: GPL-2.0-or-later
// BWM: la KCM de pantallas (QML original de kscreen) edita y guarda a través del gestor común.
#include <KPluginMetaData>
#include <KQuickConfigModule>
#include <KQuickConfigModuleLoader>

#include <QAbstractItemModel>
#include <QFile>
#include <QJsonArray>
#include <QJsonDocument>
#include <QJsonObject>
#include <QQmlEngine>
#include <QSignalSpy>
#include <QTemporaryDir>
#include <QTest>

class ScreensKcmTest : public QObject
{
    Q_OBJECT
    QTemporaryDir m_dir;
    QString state() const { return m_dir.filePath(QStringLiteral("state.json")); }
    QString log() const { return m_dir.filePath(QStringLiteral("apply.log")); }

    KQuickConfigModule *load(std::shared_ptr<QQmlEngine> engine)
    {
        const KPluginMetaData data(QStringLiteral(BWM_SCREENS_PLUGIN));
        auto result = KQuickConfigModuleLoader::loadModule(data, this, {}, engine);
        if (!result.plugin) {
            qWarning() << result.errorString;
            return nullptr;
        }
        return result.plugin;
    }
    static int row(QAbstractItemModel *model, const QString &name)
    {
        for (int i = 0; i < model->rowCount(); ++i) {
            if (model->data(model->index(i, 0), model->roleNames().key("name")).toString() == name) {
                return i;
            }
        }
        return -1;
    }
    static int role(QAbstractItemModel *model, const char *name)
    {
        return model->roleNames().key(name);
    }

private Q_SLOTS:
    void init()
    {
        QFile::remove(log());
        QFile::remove(state());
        QVERIFY(QFile::copy(QStringLiteral(BWM_SCREENS_FIXTURE), state()));
        QFile::setPermissions(state(), QFile::ReadOwner | QFile::WriteOwner);
        qputenv("BWM_FAKE_STATE", QFile::encodeName(state()));
        qputenv("BWM_FAKE_LOG", QFile::encodeName(log()));
        qputenv("BWM_MONITOR_MANAGER", BWM_SCREENS_FAKE_MANAGER);
        qunsetenv("HYPRLAND_INSTANCE_SIGNATURE"); // Sin vigilante de la sesión real.
    }

    void editsAndSavesThroughManager()
    {
        auto engine = std::make_shared<QQmlEngine>();
        auto *kcm = load(engine);
        QVERIFY(kcm);
        QVERIFY(kcm->mainUi()); // El QML original se compila.
        kcm->load();
        QTRY_VERIFY(kcm->property("backendReady").toBool());
        auto *model = kcm->property("outputModel").value<QAbstractItemModel *>();
        QVERIFY(model);
        QCOMPARE(model->rowCount(), 2);
        QVERIFY(kcm->property("multipleScreensAvailable").toBool());
        QVERIFY(kcm->property("perOutputScaling").toBool());
        QVERIFY(!kcm->needsSave());

        const int lg = row(model, QStringLiteral("DP-1"));
        const QStringList resolutions = model->data(model->index(lg, 0), role(model, "resolutions")).toStringList();
        QVERIFY(!resolutions.isEmpty());
        QVERIFY(model->setData(model->index(lg, 0), 1, role(model, "resolutionIndex")));
        QVERIFY(model->setData(model->index(lg, 0), 1.25, role(model, "scale")));
        QVERIFY(model->setData(model->index(lg, 0), 8 /* Right */, role(model, "rotation")));
        QTRY_VERIFY(kcm->needsSave());
        kcm->save();
        QTRY_VERIFY(QFile::exists(log()));
        QFile file(log());
        QVERIFY(file.open(QIODevice::ReadOnly));
        const QJsonArray applied = QJsonDocument::fromJson(file.readLine()).array();
        QCOMPARE(applied.size(), 3);
        const QJsonObject edited = applied.at(0).toObject();
        QCOMPARE(edited.value(QStringLiteral("name")).toString(), QStringLiteral("DP-1"));
        QCOMPARE(edited.value(QStringLiteral("scale")).toDouble(), 1.25);
        QCOMPARE(edited.value(QStringLiteral("transform")).toInt(), 3);
        QCOMPARE(edited.value(QStringLiteral("width")).toInt(), 2560);
        // Lo que la página no edita (escritorios, pantalla sin descripción) queda igual.
        QCOMPARE(applied.at(1).toObject().value(QStringLiteral("workspaces")).toString(), QStringLiteral("1-9"));
        QCOMPARE(applied.at(2).toObject().value(QStringLiteral("name")).toString(), QStringLiteral("HDMI-A-1"));
        // Tras guardar, se relee y deja de haber cambios pendientes.
        QTRY_VERIFY_WITH_TIMEOUT(!kcm->needsSave(), 3000);
        delete kcm;
    }

    void disablingEveryScreenIsRefused()
    {
        auto engine = std::make_shared<QQmlEngine>();
        auto *kcm = load(engine);
        QVERIFY(kcm);
        kcm->load();
        QTRY_VERIFY(kcm->property("backendReady").toBool());
        auto *model = kcm->property("outputModel").value<QAbstractItemModel *>();
        QSignalSpy invalid(kcm, SIGNAL(invalidConfig(InvalidConfigReason)));
        for (int i = 0; i < model->rowCount(); ++i) {
            model->setData(model->index(i, 0), false, role(model, "enabled"));
        }
        QTRY_VERIFY(invalid.count() > 0);
        kcm->save();
        QTest::qWait(300);
        QVERIFY(!QFile::exists(log()));
        delete kcm;
    }
};

QTEST_MAIN(ScreensKcmTest)
#include "test-screens-kcm.moc"
