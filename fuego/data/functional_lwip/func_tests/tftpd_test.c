#include <stdio.h>
#include <fcntl.h>
#include <unistd.h>
#include "lwip/init.h"
#include "lwip/sys.h"
#include "lwip/mem.h"
#include "lwip/memp.h"
#include "lwip/pbuf.h"
#include "lwip/tcp.h"
#include "lwip/tcpip.h"
#include "lwip/netif.h"
#include "lwip/stats.h"

#include "lwip/apps/tftp_server.h"
#include <string.h>

#include "netif/tapif.h"

#define TAP						1
#define TUN						2
#define UNIX_C					3
#define UNIX_S					4
#define ETHERNET				5

#ifndef INTERFACE
#define INTERFACE				TAP
#endif

struct netif netif;

static void tcpip_init_done(void *arg) {
	ip_addr_t ipaddr, netmask, gateway;
	sys_sem_t *sem;
	sem = arg;

	/*
	 CHANGE THESE to suit your own network configuration:
	 */
	IP4_ADDR(&ipaddr, 192, 168, 1, 3);
	IP4_ADDR(&gateway, 192, 168, 1, 1);
	IP4_ADDR(&netmask, 255, 255, 255, 0);

#if INTERFACE==TAP
	netif_set_default(
			netif_add(&netif, &ipaddr, &netmask, &gateway, NULL, tapif_init,
					tcpip_input));
#endif

	netif_set_link_up(&netif);
	netif_set_up(&netif);
	sys_sem_signal(sem);

}

void* tftp_open_handler(const char* fname, const char* mode, u8_t write)
{
	long fd = open(fname, write ? O_CREAT|O_RDWR : O_RDONLY, 0666);
	return (void*)fd;
}

void tftp_close_handler(void* handle)
{
	close((long)handle);
}

int tftp_read_handler(void* handle, void* buf, int bytes)
{
	int size = 0;
	size = (int)read((long)handle, buf, bytes);
	if(size < 0) {
		printf("read size: %d, bytes: %d\n", size, bytes);
		return -1;
	}
	char dump[20] = {'\0'};
	memcpy(dump, buf, sizeof(dump)-1);
	printf("buf: %s\n", dump);
	return size;
}

static void tftp_error_handler(void* handle, int err, const char* msg, int size)
{
	(void)handle;
	fprintf(stderr, "tftp error %d: %.*s\n", err, size, msg);
}

int tftp_write_handler(void* handle, struct pbuf* p)
{
	size_t size = 0;
	size = write((long)handle, p->payload, p->len);
	printf("write size: %d, p->len: %d\n", (int)size, p->len);
	if(size < 0) {
		printf("write size: %d, p->len: %d\n", (int)size, p->len);
		return -1;
	}

	return 0;
}

int main() {
	sys_sem_t sem;

	if (sys_sem_new(&sem, 0) != ERR_OK) {
		LWIP_ASSERT("failed to create semaphore", 0);
	}
	tcpip_init(tcpip_init_done, &sem);

	struct tftp_context ctx;
	memset(&ctx, 0, sizeof(ctx));
	ctx.open = tftp_open_handler;
	ctx.close = tftp_close_handler;
	ctx.read = tftp_read_handler;
	ctx.write = tftp_write_handler;
	ctx.error = tftp_error_handler;
	tftp_init_server(&ctx);

	while (1) {
		sleep(1);
	};

	return 0;
}
