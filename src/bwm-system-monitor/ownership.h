// SPDX-License-Identifier: GPL-2.0-or-later
#pragma once
#include <QHash>
#include <QSet>
#include <QString>
#include <QStringList>
#include <sys/types.h>

namespace Bwm {
struct Identity {
  qint64 pid = 0, parent = 0;
  quint64 start = 0;
  uid_t uid = uid_t(-1);
  QString executable;
  QStringList arguments;
};
struct Policy {
  QString repo, data, quickshell, xwayland;
  qint64 compositorPid = 0;
  quint64 compositorStart = 0;
  uid_t uid = uid_t(-1);
};
Identity readIdentity(qint64 pid,
                      const QString &procRoot = QStringLiteral("/proc"));
QString classify(const Identity &process, const Policy &policy);
QHash<qint64, QString>
classifySnapshot(const QHash<qint64, Identity> &processes,
                 const Policy &policy);
} // namespace Bwm
