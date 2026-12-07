// SPDX-License-Identifier: GPL-2.0-or-later
#pragma once
#include "runtime.h"
#include <QAbstractProxyModel>
#include <QPersistentModelIndex>
#include <qqmlintegration.h>
class ApplicationModel : public QAbstractProxyModel {
  Q_OBJECT
  QML_ELEMENT
  Q_PROPERTY(QStringList availableAttributes READ availableAttributes NOTIFY
                 nativeChanged)
  Q_PROPERTY(QStringList enabledAttributes READ enabledAttributes WRITE
                 setEnabledAttributes NOTIFY enabledAttributesChanged)
  Q_PROPERTY(QObject *attributesModel READ attributesModel NOTIFY nativeChanged)
  Q_PROPERTY(bool available READ available NOTIFY nativeChanged)
  Q_PROPERTY(bool enabled READ enabled WRITE setEnabled NOTIFY enabledChanged)
  Q_PROPERTY(QVariantMap cgroupMapping READ cgroupMapping WRITE setCgroupMapping
                 NOTIFY mappingChanged)
  Q_PROPERTY(QVariantMap applicationOverrides READ applicationOverrides WRITE
                 setApplicationOverrides NOTIFY overridesChanged)
public:
  explicit ApplicationModel(QObject *parent = nullptr);
  void setSourceModel(QAbstractItemModel *source) override;
  QModelIndex mapToSource(const QModelIndex &) const override;
  QModelIndex sibling(int row, int column,
                      const QModelIndex &index) const override {
    return this->index(row, column, index.parent());
  }
  bool hasChildren(const QModelIndex &parent = {}) const override {
    return !parent.isValid() && rowCount() > 0;
  }
  Qt::ItemFlags flags(const QModelIndex &index) const override {
    return index.isValid() ? Qt::ItemIsEnabled | Qt::ItemIsSelectable |
                                 Qt::ItemNeverHasChildren
                           : Qt::NoItemFlags;
  }
  QModelIndex mapFromSource(const QModelIndex &) const override;
  QModelIndex index(int, int, const QModelIndex &parent = {}) const override;
  QModelIndex parent(const QModelIndex &) const override { return {}; }
  int rowCount(const QModelIndex &parent = {}) const override;
  int columnCount(const QModelIndex &parent = {}) const override;
  QVariant data(const QModelIndex &, int role = Qt::DisplayRole) const override;
  QVariant headerData(int, Qt::Orientation,
                      int role = Qt::DisplayRole) const override;
  QHash<int, QByteArray> roleNames() const override;
  QStringList availableAttributes() const;
  QStringList enabledAttributes() const { return m_attributes; }
  void setEnabledAttributes(const QStringList &);
  QObject *attributesModel() const;
  bool available() const;
  bool enabled() const { return m_enabled; }
  void setEnabled(bool);
  QVariantMap cgroupMapping() const { return m_mapping; }
  void setCgroupMapping(const QVariantMap &);
  QVariantMap applicationOverrides() const { return m_overrides; }
  void setApplicationOverrides(const QVariantMap &);
signals:
  void nativeChanged();
  void enabledAttributesChanged();
  void enabledChanged();
  void mappingChanged();
  void overridesChanged();

private:
  struct Row {
    QPersistentModelIndex source;
    QList<qint64> pids;
    bool adjusted = false;
  };
  QList<Row> m_rows;
  QVariantMap m_mapping, m_overrides;
  QStringList m_attributes;
  bool m_enabled = true, m_pending = false, m_group = false;
  void schedule();
  void rebuild();
  void apply();
  Runtime *m_runtime;
};
