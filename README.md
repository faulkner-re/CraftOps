# CraftOps

Version Controlled Minecraft Server repo for home use.

## First Time Setup

Download and install the following dependencies:

- [Amazon Corretto 25](https://docs.aws.amazon.com/corretto/latest/corretto-25-ug/downloads-list.html)
- [Minecraft Server Download](https://www.minecraft.net/en-us/download/server)
- [Gooby_RCON](https://github.com/GoobyFRS/Gooby_RCON)

### Running the Server

```shell
cd /path/to/your/minecraft/server/directory
git clone https://github.com/faulkner-re/CraftOps.git
cd CraftOps
sudo cp minecraft_server.service /etc/systemd/system/minecraft_server.service
sudo systemctl daemon-reload
sudo systemctl enable minecraft_server
sudo systemctl start minecraft_server
```

### Updating the Server JAR

Run the interactive updater from the repo directory. It downloads the chosen Mojang or Paper release, verifies it, and installs it as `prod_server.jar`:

```shell
python3 get_new_jar.py
sudo systemctl restart minecraft_server
```

The previous JAR is kept as `prev_server.jar` for rollback:

```shell
cp prev_server.jar prod_server.jar && sudo systemctl restart minecraft_server
```

### Community

Join the [Discord](https://discord.gg/ge6necsyxR).

## License

CraftOps is source-available under the [MIT License with the Commons Clause](LICENSE). You may use it to run your own servers, change it, and share it for free. You may not sell it, or charge others for hosting or supporting it.
