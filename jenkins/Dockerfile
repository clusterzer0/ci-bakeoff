# Throwaway Jenkins controller for the bake-off, pinned to the LTS Sol runs. Plugins are resolved at build time (see plugins.txt);
# the resolved versions are printed by `jenkins-plugin-cli --list` and recorded with the trial.
FROM jenkins/jenkins:2.580.3-lts-jdk21
USER root
RUN apt-get update && apt-get install -y --no-install-recommends docker-cli && rm -rf /var/lib/apt/lists/*
USER jenkins
COPY plugins.txt /usr/share/jenkins/ref/plugins.txt
RUN jenkins-plugin-cli --plugin-file /usr/share/jenkins/ref/plugins.txt
# The config lives outside /var/jenkins_home: that path is a persistent volume, and a copy placed in it is shadowed by the volume's
# older copy on every restart after the first.
COPY casc.yaml /usr/share/jenkins/casc.yaml
ENV CASC_JENKINS_CONFIG=/usr/share/jenkins/casc.yaml JAVA_OPTS="-Djenkins.install.runSetupWizard=false"
