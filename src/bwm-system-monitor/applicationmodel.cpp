// SPDX-License-Identifier: GPL-2.0-or-later
#include "applicationmodel.h"
#include <QTimer>
#include <processcore/formatter.h>
using M = KSysGuard::ProcessDataModel;
ApplicationModel::ApplicationModel(QObject *parent)
    : QAbstractProxyModel(parent), m_runtime(Runtime::shared()) {
  connect(m_runtime, &Runtime::changed, this, &ApplicationModel::schedule);
}
void ApplicationModel::setSourceModel(QAbstractItemModel *source) {
  if (sourceModel() == source)
    return;
  beginResetModel();
  if (sourceModel())
    sourceModel()->disconnect(this);
  QAbstractProxyModel::setSourceModel(source);
  m_rows.clear();
  m_group = false;
  endResetModel();
  if (source) {
    connect(source, &QAbstractItemModel::modelAboutToBeReset, this,
            [this] { beginResetModel(); });
    connect(source, &QAbstractItemModel::modelReset, this, [this] {
      m_rows.clear();
      m_group = false;
      endResetModel();
      schedule();
    });
    connect(source, &QAbstractItemModel::rowsInserted, this,
            &ApplicationModel::schedule);
    connect(source, &QAbstractItemModel::rowsRemoved, this,
            &ApplicationModel::schedule);
    connect(source, &QAbstractItemModel::layoutChanged, this,
            &ApplicationModel::schedule);
    connect(source, &QAbstractItemModel::dataChanged, this,
            &ApplicationModel::schedule);
    connect(source, SIGNAL(availableChanged()), this, SIGNAL(nativeChanged()));
    apply();
  }
  emit nativeChanged();
  schedule();
}
void ApplicationModel::apply() {
  if (!sourceModel())
    return;
  if (sourceModel()->property("enabledAttributes").toStringList() !=
      m_attributes)
    sourceModel()->setProperty("enabledAttributes", m_attributes);
  sourceModel()->setProperty("enabled", m_enabled);
  sourceModel()->setProperty("cgroupMapping", m_mapping);
  sourceModel()->setProperty("applicationOverrides", m_overrides);
}
QStringList ApplicationModel::availableAttributes() const {
  return sourceModel()
             ? sourceModel()->property("availableAttributes").toStringList()
             : QStringList();
}
QObject *ApplicationModel::attributesModel() const {
  return sourceModel()
             ? sourceModel()->property("attributesModel").value<QObject *>()
             : nullptr;
}
bool ApplicationModel::available() const {
  return sourceModel() && sourceModel()->property("available").toBool();
}
void ApplicationModel::setEnabledAttributes(const QStringList &v) {
  if (v == m_attributes)
    return;
  m_attributes = v;
  m_runtime->ensureAttributes(v);
  apply();
  emit enabledAttributesChanged();
  schedule();
}
void ApplicationModel::setEnabled(bool v) {
  if (v == m_enabled)
    return;
  m_enabled = v;
  apply();
  emit enabledChanged();
}
void ApplicationModel::setCgroupMapping(const QVariantMap &v) {
  if (v == m_mapping)
    return;
  m_mapping = v;
  apply();
  emit mappingChanged();
  schedule();
}
void ApplicationModel::setApplicationOverrides(const QVariantMap &v) {
  if (v == m_overrides)
    return;
  m_overrides = v;
  apply();
  emit overridesChanged();
  schedule();
}
void ApplicationModel::schedule() {
  if (m_pending)
    return;
  m_pending = true;
  QTimer::singleShot(0, this, [this] {
    m_pending = false;
    rebuild();
  });
}
void ApplicationModel::rebuild() {
  if (!sourceModel())
    return;
  QList<Row> rows;
  for (int r = 0; r < sourceModel()->rowCount(); ++r) {
    Row row;
    row.source = sourceModel()->index(r, 0);
    const auto native = sourceModel()->data(row.source, M::PIDs).toList();
    for (const auto &value : native) {
      auto pid = value.toLongLong();
      if (m_runtime->contains(pid))
        row.adjusted = true;
      else
        row.pids.append(pid);
    }
    if (!row.adjusted || !row.pids.isEmpty())
      rows.append(row);
  }
  bool group = !m_runtime->pids().isEmpty();
  bool equal = rows.size() == m_rows.size() && group == m_group;
  if (equal)
    for (int r = 0; r < rows.size(); ++r)
      if (rows[r].source != m_rows[r].source) {
        equal = false;
        break;
      }
  if (!equal)
    beginResetModel();
  m_rows = rows;
  m_group = group;
  if (!equal)
    endResetModel();
  else if (rowCount() && columnCount())
    emit dataChanged(index(0, 0), index(rowCount() - 1, columnCount() - 1));
}
QModelIndex ApplicationModel::mapToSource(const QModelIndex &i) const {
  if (!i.isValid() || i.model() != this || i.row() >= m_rows.size())
    return {};
  return QModelIndex(m_rows[i.row()].source).siblingAtColumn(i.column());
}
QModelIndex ApplicationModel::mapFromSource(const QModelIndex &i) const {
  if (!i.isValid())
    return {};
  for (int r = 0; r < m_rows.size(); ++r)
    if (m_rows[r].source.row() == i.row())
      return index(r, i.column());
  return {};
}
int ApplicationModel::rowCount(const QModelIndex &p) const {
  return p.isValid() ? 0 : m_rows.size() + int(m_group);
}
int ApplicationModel::columnCount(const QModelIndex &p) const {
  return p.isValid() || !sourceModel() ? 0 : sourceModel()->columnCount();
}
QModelIndex ApplicationModel::index(int r, int c, const QModelIndex &p) const {
  return p.isValid() || r < 0 || c < 0 || r >= rowCount() || c >= columnCount()
             ? QModelIndex()
             : createIndex(r, c);
}
QVariant ApplicationModel::headerData(int n, Qt::Orientation o,
                                      int role) const {
  return sourceModel() ? sourceModel()->headerData(n, o, role) : QVariant();
}
QHash<int, QByteArray> ApplicationModel::roleNames() const {
  return sourceModel() ? sourceModel()->roleNames() : QHash<int, QByteArray>();
}
QVariant ApplicationModel::data(const QModelIndex &i, int role) const {
  if (!i.isValid() || i.model() != this || i.row() >= rowCount() ||
      i.column() >= m_attributes.size())
    return {};
  const bool group = i.row() == m_rows.size();
  const auto attribute = m_attributes[i.column()];
  const auto source = mapToSource(i);
  const bool adjusted = group || m_rows[i.row()].adjusted;
  if (!adjusted)
    return sourceModel()->data(source, role);
  QList<qint64> pids;
  if (group) {
    for (const auto &pid : m_runtime->pids())
      pids.append(pid.toLongLong());
  } else
    pids = m_rows[i.row()].pids;
  if (role == M::PIDs) {
    QVariantList result;
    for (auto pid : pids)
      result.append(pid);
    return result;
  }
  if (group && role == Qt::ToolTipRole)
    return tr("BWM desktop components (%1 processes)").arg(pids.size());
  if (role != Qt::DisplayRole && role != M::Value &&
      role != M::FormattedValue) {
    return group ? sourceModel()->headerData(i.column(), Qt::Horizontal, role)
                 : sourceModel()->data(source, role);
  }
  if (group) {
    if (attribute == "appName")
      return "BWM";
    if (attribute == "menuId")
      return "bwm.desktop";
    if (attribute == "iconName")
      return "preferences-desktop";
  }
  if (!Runtime::additive(attribute)) {
    if (!group && (attribute == "appName" || attribute == "menuId" ||
                   attribute == "iconName"))
      return sourceModel()->data(source, role);
    return {}; // No guessed averages or totals for unsupported attributes.
  }
  auto value = m_runtime->aggregate(pids, attribute);
  if (role == M::Value || !value.isValid())
    return value;
  const auto unit = sourceModel()
                        ->headerData(i.column(), Qt::Horizontal, M::Unit)
                        .value<KSysGuard::Unit>();
  return KSysGuard::Formatter::formatValue(value, unit);
}
