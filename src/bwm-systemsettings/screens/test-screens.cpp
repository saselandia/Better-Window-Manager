// SPDX-License-Identifier: GPL-2.0-or-later
// BWM: conversión monitor-manager.py ↔ KScreen::Config de la página de pantallas de Breeze.
#include "bwmbackend.h"

#include <kscreen/mode.h>
#include <kscreen/output.h>

#include <QFile>
#include <QJsonDocument>
#include <QJsonObject>
#include <QTest>

using namespace KScreen;

static QJsonArray fixture()
{
    QFile file(QStringLiteral(BWM_SCREENS_FIXTURE));
    if (!file.open(QIODevice::ReadOnly)) {
        qFatal("fixture");
    }
    return QJsonDocument::fromJson(file.readAll()).array();
}

class ScreensBackendTest : public QObject
{
    Q_OBJECT
private Q_SLOTS:
    void readsManagerList()
    {
        const auto config = BwmScreens::fromManager(fixture());
        QCOMPARE(config->outputs().size(), 2); // Sin descripción: nunca por conector.
        const auto lg = config->output(1);
        QCOMPARE(lg->name(), QStringLiteral("DP-1"));
        QCOMPARE(lg->modes().size(), 4); // Modos repetidos de Hyprland, una vez.
        QCOMPARE(lg->currentMode()->size(), QSize(3840, 2160));
        QVERIFY(qFuzzyCompare(lg->currentMode()->refreshRate(), 60.0f));
        QCOMPARE(lg->pos(), QPoint(2560, 0));
        QCOMPARE(lg->scale(), 1.5);
        QCOMPARE(config->logicalSizeForOutputInt(*lg), QSize(2560, 1440));
        const auto msi = config->output(2);
        QCOMPARE(msi->priority(), 1u);
        QCOMPARE(msi->rotation(), Output::None); // transform 4 = reflejo sin giro.
        QVERIFY(qFuzzyCompare(msi->currentMode()->refreshRate(), 239.97f)); // 240.0 redondeado.
        QVERIFY(config->supportedFeatures() & Config::Feature::PerOutputScaling);
        QVERIFY(config->supportedFeatures() & Config::Feature::OutputReplication);
    }

    void writesBackOnlyWhatChanged()
    {
        const QJsonArray original = fixture();
        const auto config = BwmScreens::fromManager(original);
        QString error;
        QJsonArray back = BwmScreens::toManager(config, original, &error);
        QVERIFY(error.isEmpty());
        QCOMPARE(back.size(), 3);
        const auto msi = back.at(1).toObject();
        QCOMPARE(msi.value(QStringLiteral("transform")).toInt(), 4); // El reflejo se conserva.
        QCOMPARE(msi.value(QStringLiteral("workspaces")).toString(), QStringLiteral("1-9"));
        QCOMPARE(back.at(2).toObject(), original.at(2).toObject());

        const auto lg = config->output(1);
        lg->setCurrentModeId(QStringLiteral("2560x1440@59.95"));
        lg->setRotation(Output::Right);
        lg->setScale(1.0);
        lg->setPos(QPoint(2560, 100));
        back = BwmScreens::toManager(config, original, &error);
        const auto edited = back.at(0).toObject();
        QCOMPARE(edited.value(QStringLiteral("width")).toInt(), 2560);
        QCOMPARE(edited.value(QStringLiteral("refreshRate")).toDouble(), 59.95);
        QCOMPARE(edited.value(QStringLiteral("transform")).toInt(), 3);
        QCOMPARE(edited.value(QStringLiteral("y")).toInt(), 100);
        QCOMPARE(edited.value(QStringLiteral("description")).toString(), original.at(0).toObject().value(QStringLiteral("description")).toString());
    }

    void primaryTakesWorkspacesLikeSetPrimary()
    {
        const QJsonArray original = fixture();
        const auto config = BwmScreens::fromManager(original);
        config->setOutputPriority(config->output(1), 1);
        QString error;
        const QJsonArray back = BwmScreens::toManager(config, original, &error);
        QVERIFY(back.at(0).toObject().value(QStringLiteral("is_primary")).toBool());
        QVERIFY(!back.at(1).toObject().value(QStringLiteral("is_primary")).toBool());
        QCOMPARE(back.at(0).toObject().value(QStringLiteral("workspaces")).toString(), QStringLiteral("1-9"));
        QCOMPARE(back.at(1).toObject().value(QStringLiteral("workspaces")).toString(), QStringLiteral("10"));
    }

    void mirrorAndDisable()
    {
        QJsonArray original = fixture();
        auto config = BwmScreens::fromManager(original);
        config->output(1)->setReplicationSource(2);
        QString error;
        QJsonArray back = BwmScreens::toManager(config, original, &error);
        QCOMPARE(back.at(0).toObject().value(QStringLiteral("mirrorOf")).toString(),
                 original.at(1).toObject().value(QStringLiteral("description")).toString());
        // Y se vuelve a leer como réplica.
        const auto reread = BwmScreens::fromManager(back);
        QCOMPARE(reread->output(1)->replicationSource(), 2);

        config = BwmScreens::fromManager(original);
        config->output(1)->setEnabled(false);
        back = BwmScreens::toManager(config, original, &error);
        QVERIFY(back.at(0).toObject().value(QStringLiteral("disabled")).toBool());
        QVERIFY(BwmScreens::canBeApplied(config, &error));
        config->output(2)->setEnabled(false);
        QVERIFY(!BwmScreens::canBeApplied(config, &error));
        QVERIFY(!error.isEmpty());
    }

    void managerFailureIsReported()
    {
        qputenv("BWM_MONITOR_MANAGER", QFile::encodeName(QStringLiteral("/nonexistent/monitor-manager.py")));
        QByteArray out;
        QString error;
        QVERIFY(!BwmScreens::runManager({QStringLiteral("list")}, &out, &error));
        QVERIFY(!error.isEmpty());
        qunsetenv("BWM_MONITOR_MANAGER");
    }
};

QTEST_GUILESS_MAIN(ScreensBackendTest)
#include "test-screens.moc"
