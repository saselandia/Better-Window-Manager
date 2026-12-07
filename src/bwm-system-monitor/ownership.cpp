// SPDX-License-Identifier: GPL-2.0-or-later
#include "ownership.h"
#include <QDir>
#include <QFile>
#include <QFileInfo>
#include <sys/stat.h>

namespace Bwm {
static QString canonical(const QString &path) {
  return QFileInfo(path).canonicalFilePath();
}
Identity readIdentity(qint64 pid, const QString &root) {
  Identity result;
  result.pid = pid;
  const QString base = root + '/' + QString::number(pid);
  struct stat info{};
  if (::stat(QFile::encodeName(base), &info) != 0)
    return result;
  result.uid = info.st_uid;
  QFile file(base + "/stat");
  if (!file.open(QIODevice::ReadOnly))
    return result;
  auto data = file.readAll();
  auto parts = data.mid(data.lastIndexOf(')') + 2).simplified().split(' ');
  if (parts.size() < 20 || parts[0] == "Z" || parts[0] == "X")
    return result;
  result.parent = parts[1].toLongLong();
  result.start = parts[19].toULongLong();
  result.executable = canonical(base + "/exe");
  QFile args(base + "/cmdline");
  if (args.open(QIODevice::ReadOnly)) {
    const auto bytes = args.read(65536);
    for (const auto &arg : bytes.split('\0'))
      if (!arg.isEmpty())
        result.arguments.append(QString::fromLocal8Bit(arg));
  }
  return result;
}
QString classify(const Identity &p, const Policy &policy) {
  if (!p.start || p.uid != policy.uid)
    return {};
  if (p.pid == policy.compositorPid && p.start == policy.compositorStart)
    return "compositor";
  if (policy.repo.isEmpty() || policy.data.isEmpty() || p.executable.isEmpty())
    return {};
  if (!policy.xwayland.isEmpty() && p.executable == policy.xwayland &&
      p.parent == policy.compositorPid)
    return "compositor-helper";
  const auto bin = policy.data + "/bwm/bin/";
  static const QSet<QString> native = {"bwm-plasma-host", "bwm-decorator",
                                       "bwm-kglobalaccel", "bwm-screenshot"};
  for (const auto &name : native)
    if (p.executable == bin + name)
      return "desktop-helper";
  const auto &args = p.arguments;
  if (p.executable == policy.quickshell && args.size() > 1) {
    if (args.contains("ipc") || args.contains("log") || args.contains("list"))
      return {};
    for (int n = 1; n + 1 < args.size(); ++n) {
      if ((args[n] == "-c" || args[n] == "--config") && args[n + 1] == "ii")
        return "desktop-shell";
      if (args[n] == "-p" || args[n] == "--path") {
        static const QSet<QString> qml = {"settings.qml", "plasmaSettings.qml",
                                          "retroSettings.qml",
                                          "bwmWelcome.qml"};
        const auto path = canonical(args[n + 1]);
        if (qml.contains(QFileInfo(path).fileName()) &&
            QFileInfo(path).path() == policy.repo + "/config/quickshell/ii")
          return "desktop-interface";
        if (path == policy.repo + "/config/quickshell/bwmenu/shell.qml")
          return "desktop-interface";
      }
    }
  }
  // Interpreted services must be an exact BWM script and an explicit service
  // mode. Do not match command-line substrings, generic Python, or descendants
  // of Hyprland.
  const auto exe = QFileInfo(p.executable).fileName();
  if (!exe.startsWith("python3") || args.size() < 2)
    return {};
  const QString script = canonical(args[1]);
  const auto hypr = policy.repo + "/config/hypr/";
  const QHash<QString, QStringList> scripts = {
      {hypr + "scripts/window-guard.py", {"watch"}},
      {hypr + "scripts/bwm-bookmarks-sync.py", {"watch"}},
      {hypr + "scripts/bwm_polkit.py", {"run"}},
      {hypr + "scripts/bwm-menu.py", {"--gui", "--watch-appearance"}},
      {hypr + "skins/plasma/scripts/kde-config-bridge.py", {"watch"}},
  };
  if (args.size() > 2 && scripts.value(script).contains(args[2]))
    return "desktop-service";
  return {};
}
QHash<qint64, QString> classifySnapshot(const QHash<qint64, Identity> &ps,
                                        const Policy &policy) {
  QHash<qint64, QString> members;
  for (const auto &p : ps) {
    auto reason = classify(p, policy);
    if (!reason.isEmpty())
      members.insert(p.pid, reason);
  }
  // Only single-purpose shell launchers directly owned by this compositor.
  // Never inherit ownership into their descendants: applications keep their
  // identity.
  for (const auto &p : ps) {
    if (p.uid != policy.uid || !p.start || p.parent != policy.compositorPid)
      continue;
    const auto shell = QFileInfo(p.executable).fileName();
    if (shell != "bash" && shell != "dash" && shell != "sh")
      continue;
    QList<qint64> children;
    for (const auto &child : ps)
      if (child.parent == p.pid && child.start)
        children.append(child.pid);
    if (children.size() == 1 && members.contains(children[0]))
      members.insert(p.pid, "service-launcher");
  }
  return members;
}
} // namespace Bwm
