// SPDX-License-Identifier: GPL-2.0-or-later
#pragma once
#include <QObject>
#include <KConfigWatcher>
#include <KSvg/ImageSet>
#include <Plasma/Theme>
#include <QFileSystemWatcher>
#include <QTimer>

// Hyprland advertises ext-background-effect even while blur is disabled. Plasma
// interprets that capability as an active effect; keep its shared native image
// set selectors consistent with the KDE setting translated by the BWM bridge.
class ThemeEffectPolicy : public QObject {
    Q_OBJECT
public:
    explicit ThemeEffectPolicy(QObject *parent = nullptr);
private:
    void apply();
    Plasma::Theme m_theme;
    KSvg::ImageSet m_images;
    KSharedConfig::Ptr m_config;
    KConfigWatcher::Ptr m_watcher;
    QFileSystemWatcher m_files;
    QTimer m_reload;
};
