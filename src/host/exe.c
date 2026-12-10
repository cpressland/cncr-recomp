/* cncr, the program: the host's cncr_main (main.c). The app will load the
 * same game as libcncr.dylib and enter it the same way. */
int cncr_main(int argc, char **argv);

int main(int argc, char **argv) { return cncr_main(argc, argv); }
