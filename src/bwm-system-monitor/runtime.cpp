// SPDX-License-Identifier: GPL-2.0-or-later
#include "runtime.h"
#include <QCoreApplication>
#include <QDir>
#include <QFileInfo>
#include <QPointer>
#include <QQmlEngine>
#include <QStandardPaths>
#include <cmath>
#include <unistd.h>
using M = KSysGuard::ProcessDataModel;
Runtime::Runtime(QObject *parent) : QObject(parent) {
  m_policy.repo =
      QFileInfo(qEnvironmentVariable("BWM_MONITOR_ROOT")).canonicalFilePath();
  m_policy.data =
      QFileInfo(qEnvironmentVariable("XDG_DATA_HOME",
                                     QDir::homePath() + "/.local/share"))
          .canonicalFilePath();
  m_policy.quickshell = QFileInfo(QStandardPaths::findExecutable("quickshell"))
                            .canonicalFilePath();
  m_policy.uid = getuid();
  m_policy.xwayland =
      QFileInfo(QStandardPaths::findExecutable("Xwayland")).canonicalFilePath();
  m_policy.compositorPid =
      qEnvironmentVariableIntValue("BWM_MONITOR_COMPOSITOR_PID");
  m_policy.compositorStart =
      qEnvironmentVariable("BWM_MONITOR_COMPOSITOR_START").toULongLong();
  ensureAttributes({"pid", "uid", "name", "usage", "memory", "netInbound",
                    "netOutbound", "ioCharactersActuallyReadRate",
                    "ioCharactersActuallyWrittenRate"});
  m_processes.setFlatList(true);
  connect(&m_timer, &QTimer::timeout, this, &Runtime::refresh);
  m_timer.start(2000);
  QTimer::singleShot(0, this, &Runtime::refresh);
}
Runtime *Runtime::shared() {
  static QPointer<Runtime> value;
  if (!value)
    value = new Runtime(qApp);
  return value;
}
Runtime *Runtime::create(QQmlEngine *, QJSEngine *) {
  auto value = shared();
  QQmlEngine::setObjectOwnership(value, QQmlEngine::CppOwnership);
  return value;
}
void Runtime::ensureAttributes(const QStringList &attributes) {
  auto enabled = m_processes.enabledAttributes();
  const auto available = m_processes.availableAttributes();
  for (const auto &name : attributes)
    if (available.contains(name) && !enabled.contains(name))
      enabled.append(name);
  if (enabled != m_processes.enabledAttributes())
    m_processes.setEnabledAttributes(enabled);
}
void Runtime::refresh() {
  const auto columns = m_processes.enabledAttributes();
  const int pidColumn = columns.indexOf("pid");
  QHash<qint64, Bwm::Identity> identities;
  m_rows.clear();
  for (int row = 0; row < m_processes.rowCount(); ++row) {
    const auto index = m_processes.index(row, pidColumn);
    auto pid = m_processes.data(index, M::Value).toLongLong();
    m_rows.insert(pid, index);
    auto p = Bwm::readIdentity(pid);
    if (p.uid == m_policy.uid && p.start)
      identities.insert(pid, p);
  }
  m_reasons = Bwm::classifySnapshot(identities, m_policy);
  m_members.clear();
  for (auto pid : m_reasons.keys())
    m_members.insert(pid, identities[pid]);
  emit changed();
}
bool Runtime::contains(qint64 pid) const {
  auto i = m_members.constFind(pid);
  if (i == m_members.cend())
    return false;
  auto current = Bwm::readIdentity(pid);
  return current.start == i->start && current.uid == i->uid;
}
QVariantList Runtime::pids() const {
  auto keys = m_members.keys();
  std::sort(keys.begin(), keys.end());
  QVariantList values;
  for (auto pid : keys)
    if (contains(pid))
      values.append(pid);
  return values;
}
QVariantList Runtime::details() const {
  QVariantList result;
  for (const auto &v : pids()) {
    auto pid = v.toLongLong();
    result.append(
        QVariantMap{{"pid", pid},
                    {"name", QFileInfo(m_members[pid].executable).fileName()},
                    {"reason", m_reasons[pid]},
                    {"start", m_members[pid].start}});
  }
  return result;
}
bool Runtime::additive(const QString &id) {
  static const QSet<QString> ids = {"usage",
                                    "userUsage",
                                    "sysUsage",
                                    "memory",
                                    "vmSize",
                                    "vmRSS",
                                    "vmURSS",
                                    "vmPSS",
                                    "swap",
                                    "numThreads",
                                    "netInbound",
                                    "netOutbound",
                                    "ioCharactersReadRate",
                                    "ioCharactersWrittenRate",
                                    "ioReadSyscallsRate",
                                    "ioWriteSyscallsRate",
                                    "ioCharactersActuallyReadRate",
                                    "ioCharactersActuallyWrittenRate"};
  return ids.contains(id);
}
QVariant Runtime::aggregate(const QList<qint64> &pids,
                            const QString &attribute) const {
  if (!additive(attribute))
    return {};
  int column = m_processes.enabledAttributes().indexOf(attribute);
  if (column < 0)
    return {};
  double total = 0;
  bool known = false;
  QSet<qint64> seen;
  for (auto pid : pids) {
    if (seen.contains(pid))
      continue;
    seen.insert(pid);
    const auto row = m_rows.value(pid);
    if (!row.isValid())
      continue;
    const auto value =
        m_processes.data(QModelIndex(row).siblingAtColumn(column), M::Value);
    bool ok = false;
    double number = value.toDouble(&ok);
    if (ok && std::isfinite(number)) {
      total += number;
      known = true;
    }
  }
  return known ? QVariant(total) : QVariant();
}
