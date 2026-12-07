// SPDX-FileCopyrightText: 2026 BWM contributors
// SPDX-License-Identifier: GPL-2.0-or-later
#include "screenshot_service.h"
#include "wayland_capture.h"

#include <QApplication>
#include <QDir>
#include <QJsonArray>
#include <QJsonDocument>
#include <QJsonObject>
#include <QLocalServer>
#include <QLocalSocket>
#include <QSocketNotifier>
#include <QString>

#include <csignal>
#include <cstdio>
#include <sys/socket.h>
#include <unistd.h>

namespace {

int g_sigFd[2] = {-1, -1};

void handleUnixSignal(int)
{
    char b = 1;
    if (g_sigFd[0] >= 0) {
        const ssize_t ignored = ::write(g_sigFd[0], &b, 1);
        (void)ignored;
    }
}

QString socketPath()
{
    const QString custom = qEnvironmentVariable("BWM_SCREENSHOT_SOCKET");
    if (!custom.isEmpty())
        return custom;
    const QString rt = qEnvironmentVariable("XDG_RUNTIME_DIR");
    return (rt.isEmpty() ? QDir::tempPath() : rt) + QStringLiteral("/bwm-screenshot.sock");
}

int queryStatusClient()
{
    QLocalSocket sock;
    sock.connectToServer(socketPath());
    if (!sock.waitForConnected(1500))
        return 1;
    sock.write("status\n");
    sock.flush();
    if (!sock.waitForReadyRead(1500))
        return 1;
    const QByteArray reply = sock.readAll();
    if (reply.isEmpty())
        return 1;
    fwrite(reply.constData(), 1, size_t(reply.size()), stdout);
    if (!reply.endsWith('\n'))
        fputc('\n', stdout);
    fflush(stdout);
    return 0;
}

} // namespace

int main(int argc, char **argv)
{
    if (argc == 2 && QString::fromLocal8Bit(argv[1]) == QStringLiteral("--status"))
        return queryStatusClient();

    QApplication app(argc, argv);
    app.setApplicationName(QStringLiteral("bwm-screenshot"));
    app.setOrganizationName(QStringLiteral("BWM"));
    app.setQuitOnLastWindowClosed(false);

    if (socketpair(AF_UNIX, SOCK_STREAM | SOCK_CLOEXEC, 0, g_sigFd) == 0) {
        auto *sn = new QSocketNotifier(g_sigFd[1], QSocketNotifier::Read, &app);
        QObject::connect(sn, &QSocketNotifier::activated, &app, [&app] {
            char b = 0;
            const ssize_t ignored = ::read(g_sigFd[1], &b, 1);
            (void)ignored;
            app.quit();
        });
        std::signal(SIGTERM, handleUnixSignal);
        std::signal(SIGINT, handleUnixSignal);
    }

    BwmScreenshot::WaylandCapture capture(&app);
    BwmScreenshot::ScreenShotService service(&capture, &app);
    if (!service.registerOnSessionBus()) {
        fprintf(stderr, "bwm-screenshot: %s\n", qPrintable(service.lastError()));
        return 1;
    }

    QLocalServer server;
    QLocalServer::removeServer(socketPath());
    server.setSocketOptions(QLocalServer::UserAccessOption);
    if (!server.listen(socketPath())) {
        fprintf(stderr, "bwm-screenshot: cannot listen on %s\n", qPrintable(socketPath()));
        return 1;
    }

    QObject::connect(&server, &QLocalServer::newConnection, &app, [&] {
        while (QLocalSocket *client = server.nextPendingConnection()) {
            QObject::connect(client, &QLocalSocket::readyRead, client, [client, &capture, &service] {
                client->readAll();
                QJsonObject obj;
                obj.insert(QStringLiteral("running"), true);
                obj.insert(QStringLiteral("pid"), qint64(QCoreApplication::applicationPid()));
                obj.insert(QStringLiteral("service"), QStringLiteral("org.kde.KWin.ScreenShot2"));
                obj.insert(QStringLiteral("version"), int(service.version()));
                obj.insert(QStringLiteral("outputCaptureReady"), capture.outputCaptureReady());
                obj.insert(QStringLiteral("toplevelCaptureReady"), capture.toplevelCaptureReady());
                obj.insert(QStringLiteral("outputs"), QJsonArray::fromStringList(capture.knownOutputs()));
                obj.insert(QStringLiteral("toplevels"), capture.knownToplevelCount());
                obj.insert(QStringLiteral("completed"), qint64(service.completedCount()));
                obj.insert(QStringLiteral("lastError"), service.lastError());
                client->write(QJsonDocument(obj).toJson(QJsonDocument::Compact) + "\n");
                client->flush();
                client->disconnectFromServer();
            });
            QObject::connect(client, &QLocalSocket::disconnected, client, &QLocalSocket::deleteLater);
        }
    });

    const int rc = app.exec();
    server.close();
    QLocalServer::removeServer(socketPath());
    return rc;
}
