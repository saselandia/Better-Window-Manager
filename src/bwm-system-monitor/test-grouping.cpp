// SPDX-License-Identifier: GPL-2.0-or-later
#include "applicationmodel.h"
#include "ownership.h"
#include "runtime.h"
#include <QAbstractItemModelTester>
#include <QDir>
#include <QElapsedTimer>
#include <QFile>
#include <QProcess>
#include <QTemporaryDir>
#include <QTest>
#include <QThread>
#include <unistd.h>
class ApplicationsFixture : public QAbstractTableModel {
  Q_OBJECT
  Q_PROPERTY(QStringList availableAttributes MEMBER columns)
  Q_PROPERTY(QStringList enabledAttributes MEMBER columns)
  Q_PROPERTY(bool available READ available)
  Q_PROPERTY(bool enabled MEMBER enabled)
  Q_PROPERTY(QVariantMap cgroupMapping MEMBER mapping)
  Q_PROPERTY(QVariantMap applicationOverrides MEMBER overrides)
public:
  QStringList columns = {"appName", "menuId", "memory", "usage"};
  QVariantList members;
  bool enabled = true;
  QVariantMap mapping, overrides;
  bool available() const { return true; }
  int rowCount(const QModelIndex &p = {}) const override {
    return p.isValid() ? 0 : 1;
  }
  int columnCount(const QModelIndex &p = {}) const override {
    return p.isValid() ? 0 : columns.size();
  }
  QVariant data(const QModelIndex &i, int role) const override {
    if (role == KSysGuard::ProcessDataModel::PIDs)
      return members;
    if (role != KSysGuard::ProcessDataModel::Value && role != Qt::DisplayRole)
      return {};
    if (columns.value(i.column()) == "appName")
      return "Background Services";
    if (columns.value(i.column()) == "menuId")
      return "services";
    return 100;
  }
  QHash<int, QByteArray> roleNames() const override {
    return {{KSysGuard::ProcessDataModel::Value, "Value"},
            {KSysGuard::ProcessDataModel::PIDs, "PIDs"}};
  }
signals:
  void availableChanged();
};
class GroupingTest : public QObject {
  Q_OBJECT
  QTemporaryDir temp;
  QProcess helper, ordinary;
  Bwm::Policy policy;
private slots:
  void initTestCase() {
    policy.repo = temp.path();
    policy.data = temp.path();
    policy.uid = getuid();
    policy.quickshell = "/usr/bin/quickshell";
    policy.compositorPid = getpid();
    policy.compositorStart = Bwm::readIdentity(getpid()).start;
    qputenv("BWM_MONITOR_ROOT", temp.path().toUtf8());
    qputenv("XDG_DATA_HOME", temp.path().toUtf8());
    qputenv("BWM_MONITOR_COMPOSITOR_PID", QByteArray::number(getpid()));
    qputenv("BWM_MONITOR_COMPOSITOR_START",
            QByteArray::number(policy.compositorStart));
    QDir().mkpath(temp.path() + "/bwm/bin");
    QVERIFY(QFile::copy(QCoreApplication::applicationFilePath(),
                        temp.path() + "/bwm/bin/bwm-decorator"));
    helper.start(temp.path() + "/bwm/bin/bwm-decorator", {"--worker"});
    QVERIFY(helper.waitForStarted());
    ordinary.start("/usr/bin/sleep", {"30"});
    QVERIFY(ordinary.waitForStarted());
  }
  void exactOwnership() {
    auto p = Bwm::readIdentity(helper.processId());
    QCOMPARE(Bwm::classify(p, policy), QString("desktop-helper"));
    auto other = Bwm::readIdentity(ordinary.processId());
    QVERIFY(Bwm::classify(other, policy).isEmpty());
    other.arguments.append(temp.path() + "/bwm/bin/bwm-decorator");
    QVERIFY(Bwm::classify(other, policy).isEmpty());
    p.uid = policy.uid + 1;
    QVERIFY(Bwm::classify(p, policy).isEmpty());
    p = Bwm::readIdentity(getpid());
    QCOMPARE(Bwm::classify(p, policy), QString("compositor"));
    ++p.start;
    QVERIFY(Bwm::classify(p, policy).isEmpty());
  }
  void shellAndInterpreterAreNotEnough() {
    Bwm::Identity p;
    p.pid = 123;
    p.start = 1;
    p.uid = policy.uid;
    p.executable = policy.quickshell;
    p.arguments = {"quickshell", "-n", "-c", "ii"};
    QCOMPARE(Bwm::classify(p, policy), QString("desktop-shell"));
    p.arguments.append("ipc");
    QVERIFY(Bwm::classify(p, policy).isEmpty());
    p.arguments = {"quickshell", "-c", "other"};
    QVERIFY(Bwm::classify(p, policy).isEmpty());
    const auto folder = temp.path() + "/config/hypr/scripts";
    QDir().mkpath(folder);
    QFile script(folder + "/window-guard.py");
    QVERIFY(script.open(QIODevice::WriteOnly));
    script.close();
    p.executable = "/usr/bin/python3.14";
    p.arguments = {"python3", script.fileName(), "watch"};
    QCOMPARE(Bwm::classify(p, policy), QString("desktop-service"));
    p.arguments[2] = "audit";
    QVERIFY(Bwm::classify(p, policy).isEmpty());
    auto withX = policy;
    withX.xwayland = "/usr/bin/Xwayland";
    p.executable = withX.xwayland;
    p.parent = 1;
    QVERIFY(Bwm::classify(p, withX).isEmpty());
    p.parent = withX.compositorPid;
    QCOMPARE(Bwm::classify(p, withX), QString("compositor-helper"));
  }
  void noOwnershipInheritance() {
    auto h = Bwm::readIdentity(helper.processId()),
         other = Bwm::readIdentity(ordinary.processId());
    other.parent = h.pid;
    auto result =
        Bwm::classifySnapshot({{h.pid, h}, {other.pid, other}}, policy);
    QVERIFY(result.contains(h.pid));
    QVERIFY(!result.contains(other.pid));
  }
  void nativeMetricsAndNoDoubleCounting() {
    auto runtime = Runtime::shared();
    QTRY_VERIFY_WITH_TIMEOUT(runtime->contains(helper.processId()), 6000);
    QVERIFY(!runtime->contains(ordinary.processId()));
    QVERIFY(runtime->aggregate({helper.processId()}, "memory").toDouble() > 0);
    QVERIFY(
        !runtime->aggregate({helper.processId()}, "unknownCounter").isValid());
    ApplicationModel proxy;
    QAbstractItemModelTester tester(
        &proxy, QAbstractItemModelTester::FailureReportingMode::QtTest);
    ApplicationsFixture source;
    source.members = {helper.processId(), ordinary.processId()};
    proxy.setEnabledAttributes(source.columns);
    proxy.setSourceModel(&source);
    QTRY_COMPARE(proxy.rowCount(), 2);
    const auto ordinaryPids =
        proxy.data(proxy.index(0, 0), KSysGuard::ProcessDataModel::PIDs)
            .toList();
    QCOMPARE(ordinaryPids, QVariantList{ordinary.processId()});
    const auto bwm = proxy.index(1, 0);
    QCOMPARE(proxy.data(bwm, KSysGuard::ProcessDataModel::Value).toString(),
             QString("BWM"));
    const auto owned =
        proxy.data(bwm, KSysGuard::ProcessDataModel::PIDs).toList();
    QVERIFY(owned.contains(helper.processId()));
    QVERIFY(owned.contains(qint64(getpid())));
    QVERIFY(!owned.contains(ordinary.processId()));
    QTRY_VERIFY_WITH_TIMEOUT(
        runtime->aggregate({helper.processId()}, "usage").toDouble() > 0, 6000);
    QVERIFY(proxy.flags(bwm).testFlag(Qt::ItemIsEnabled));
    QVERIFY(!proxy.hasChildren(bwm));
    QCOMPARE(
        proxy.data(bwm.siblingAtColumn(1), KSysGuard::ProcessDataModel::Value)
            .toString(),
        QString("bwm.desktop"));
    const auto otherMemory =
        runtime->aggregate({ordinary.processId()}, "memory");
    QCOMPARE(proxy.data(proxy.index(0, 2), KSysGuard::ProcessDataModel::Value),
             otherMemory);
    // Every member is counted once even if two native groups refer to it.
    QCOMPARE(
        runtime->aggregate({helper.processId(), helper.processId()}, "memory"),
        runtime->aggregate({helper.processId()}, "memory"));
  }
  void exitedMemberIsNotReused() {
    auto runtime = Runtime::shared();
    const auto pid = helper.processId();
    QVERIFY(runtime->contains(pid));
    helper.kill();
    QVERIFY(helper.waitForFinished());
    QVERIFY(!runtime->contains(pid));
    runtime->refresh();
    QVERIFY(!runtime->pids().contains(pid));
  }
  void cleanupTestCase() {
    if (helper.state() != QProcess::NotRunning) {
      helper.kill();
      helper.waitForFinished();
    }
    ordinary.kill();
    ordinary.waitForFinished();
  }
};
int main(int argc, char **argv) {
  if (argc > 1 && QByteArray(argv[1]) == "--worker") {
    QElapsedTimer timer;
    timer.start();
    volatile quint64 value = 1;
    while (timer.elapsed() < 30000) {
      for (int n = 0; n < 200000; ++n)
        value = value * 1664525 + 1013904223;
      QThread::usleep(9000);
    }
    return 0;
  }
  QCoreApplication app(argc, argv);
  GroupingTest test;
  return QTest::qExec(&test, argc, argv);
}
#include "test-grouping.moc"
