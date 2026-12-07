// SPDX-License-Identifier: GPL-2.0-or-later
#pragma once
#include "ownership.h"
#include <QObject>
#include <QPersistentModelIndex>
#include <QTimer>
#include <processcore/process_data_model.h>
#include <qqmlintegration.h>
class QQmlEngine;
class QJSEngine;
class Runtime : public QObject {
  Q_OBJECT
  QML_ELEMENT
  QML_SINGLETON
  Q_PROPERTY(QVariantList pids READ pids NOTIFY changed)
public:
  explicit Runtime(QObject *parent = nullptr);
  static Runtime *shared();
  static Runtime *create(QQmlEngine *, QJSEngine *);
  QVariantList pids() const;
  bool contains(qint64 pid) const;
  QVariant aggregate(const QList<qint64> &pids, const QString &attribute) const;
  void ensureAttributes(const QStringList &attributes);
  Q_INVOKABLE QVariantList details() const;
  void refresh();
  static bool additive(const QString &attribute);
signals:
  void changed();

private:
  Bwm::Policy m_policy;
  QHash<qint64, Bwm::Identity> m_members;
  QHash<qint64, QString> m_reasons;
  QHash<qint64, QPersistentModelIndex> m_rows;
  KSysGuard::ProcessDataModel m_processes;
  QTimer m_timer;
};
