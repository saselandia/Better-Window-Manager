// SPDX-License-Identifier: GPL-2.0-or-later
#include "themeeffectpolicy.h"
#include <KConfigGroup>
#include <KWindowEffects>
#include <QStandardPaths>
#include <QFileInfo>

ThemeEffectPolicy::ThemeEffectPolicy(QObject *parent)
    : QObject(parent)
    , m_config(KSharedConfig::openConfig(QStringLiteral("kwinrc")))
    , m_watcher(KConfigWatcher::create(m_config))
{
    // ImageSet() shares the global set used by Plasma::Theme. The ImageSet
    // notification also catches libplasma's delayed capability/theme updates.
    // Compare before setting: setSelectors always emits even for equal values.
    connect(&m_images, &KSvg::ImageSet::imageSetChanged, this, [this] { apply(); });
    connect(&m_theme, &Plasma::Theme::themeChanged, this, [this] { apply(); });
    connect(m_watcher.get(), &KConfigWatcher::configChanged, this, [this] {
        m_config->reparseConfiguration();
        apply();
    });
    // Text edits and atomic replacements do not necessarily send KConfig's
    // D-Bus notification. Watch the directory too so a replaced file is rearmed.
    m_reload.setSingleShot(true);
    m_reload.setInterval(25);
    const QString directory = QStandardPaths::writableLocation(QStandardPaths::ConfigLocation);
    const QString file = directory + QStringLiteral("/kwinrc");
    m_files.addPath(directory);
    if (QFileInfo::exists(file)) m_files.addPath(file);
    connect(&m_files, &QFileSystemWatcher::fileChanged, &m_reload, qOverload<>(&QTimer::start));
    connect(&m_files, &QFileSystemWatcher::directoryChanged, &m_reload, qOverload<>(&QTimer::start));
    connect(&m_reload, &QTimer::timeout, this, [this, file] {
        if (QFileInfo::exists(file) && !m_files.files().contains(file)) m_files.addPath(file);
        m_config->reparseConfiguration();
        apply();
    });
    apply();
}

void ThemeEffectPolicy::apply()
{
    const bool enabled = KConfigGroup(m_config, QStringLiteral("Plugins")).readEntry("blurEnabled", true)
        && KWindowEffects::isEffectAvailable(KWindowEffects::BlurBehind);
    const QStringList selectors = enabled ? QStringList{QStringLiteral("translucent")} : QStringList{};
    if (m_images.selectors() != selectors)
        m_images.setSelectors(selectors);
}
