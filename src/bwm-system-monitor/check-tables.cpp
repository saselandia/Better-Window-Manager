// SPDX-License-Identifier: GPL-2.0-or-later
#include <KLocalizedQmlContext>
#include <KLocalizedString>
#include <QApplication>
#include <QQmlApplicationEngine>
#include <QQmlContext>
int main(int argc, char **argv) {
  QApplication app(argc, argv);
  KLocalizedString::setApplicationDomain("plasma-systemmonitor");
  QQmlApplicationEngine engine;
  engine.rootContext()->setContextObject(new KLocalizedQmlContext(&engine));
  QObject::connect(&engine, &QQmlEngine::quit, &app, &QCoreApplication::quit);
  QObject::connect(&engine, &QQmlEngine::exit, &app,
                   [&](int result) { app.exit(result); });
  engine.load(QUrl::fromLocalFile(QString::fromLocal8Bit(argv[1])));
  if (engine.rootObjects().isEmpty())
    return 2;
  return app.exec();
}
